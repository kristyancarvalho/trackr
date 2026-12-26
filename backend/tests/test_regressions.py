import asyncio
import os
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
import isolation as isolation
from PIL import Image as PillowImage
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from trackr.ai.providers import parse_score, provider_status, resolve_key
from trackr.ai.secrets import KeyStore
from trackr.articles.filters import ArticleFilters
from trackr.articles.service import list_articles, update_article
from trackr.config.models import AppConfig, ProfileConfig, TagConfig
from trackr.config.store import ConfigStore
from trackr.db.models import AIUsage, Article, Base, Source
from trackr.feeds.collector import decode_page, matches_summary
from trackr.feeds.document import Span, render_document
from trackr.feeds.fetch import FetchError, SafeFetcher
from trackr.feeds.parser import sanitize_text, translation_text
from trackr.feeds.security import UnsafeUrlError, resolve_public_address
from trackr.media.cache import image_variant
from trackr.ranking.scorer import matches_keyword, rank_articles


def memory_factory() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


class RegressionTests(unittest.TestCase):
    def test_image_variants_are_resized_once_and_stored(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            original = Path(directory) / "photo.jpg"
            PillowImage.new("RGB", (3000, 1500), "white").save(original)
            reader = image_variant(original, "reader")
            thumbnail = image_variant(original, "thumbnail")
            with PillowImage.open(reader) as image:
                self.assertEqual(image.size, (1440, 720))
            with PillowImage.open(thumbnail) as image:
                self.assertEqual(image.size, (360, 180))
            stamp = reader.stat().st_mtime_ns
            self.assertEqual(image_variant(original, "reader").stat().st_mtime_ns, stamp)

    def test_history_lists_opened_articles_newest_first(self) -> None:
        factory = memory_factory()
        with factory() as session:
            for index in range(1, 4):
                session.add(
                    Article(
                        canonical_url=f"https://example.org/{index}",
                        url_hash=str(index),
                        title=f"Article {index}",
                    )
                )
            session.commit()
        update_article(factory, 3, {"read": True})
        update_article(factory, 1, {"read": True})
        history = ArticleFilters(history=True, limit=1, default_min_score=50)
        first = list_articles(factory, history)
        self.assertEqual([item["id"] for item in first["items"]], [1])
        history.cursor = int(first["next_cursor"])
        second = list_articles(factory, history)
        self.assertEqual([item["id"] for item in second["items"]], [3])
        self.assertIsNone(second["next_cursor"])

    def test_plain_text_keeps_ampersands(self) -> None:
        self.assertEqual(sanitize_text("<b>Linux &amp; BSD</b>"), "Linux & BSD")

    def test_translation_text_keeps_paragraphs(self) -> None:
        self.assertEqual(translation_text("<p>Um &amp; dois</p><p>Three</p>"), "Um & dois\n\nThree")

    def test_pages_are_decoded_with_their_own_encoding(self) -> None:
        sentence = "Новости открытого программного обеспечения и ядра Linux. " * 5
        page = f'<html><head><meta charset="koi8-r"></head><body><p>{sentence}</p></body></html>'
        self.assertIn(sentence.strip(), decode_page(page.encode("koi8-r")))

    def test_extracted_comments_do_not_replace_the_article(self) -> None:
        summary = "Developers published release nine featuring another scheduler, improved drivers"
        summary += " and faster startup across supported machines"
        comments = "first! I never liked that project anyway, developers should feel ashamed. " * 9
        self.assertFalse(matches_summary(comments, summary))

    def test_teasers_with_feed_footers_still_accept_the_page(self) -> None:
        summary = "The toolkit adds processor and memory stress testing for desktop machines."
        summary += " The post appeared first on Example Blog with other information and news."
        page = "This toolkit brings stress testing of processor and memory to the desktop."
        self.assertTrue(matches_summary(page, summary))

    def test_articles_are_paged_from_newest_publication(self) -> None:
        factory = memory_factory()
        start = datetime(2026, 12, 20, tzinfo=UTC)
        with factory() as session:
            for index, day in enumerate((3, 1, 4, 2)):
                session.add(
                    Article(
                        canonical_url=f"https://order.example/{index}",
                        url_hash=str(index) * 64,
                        title=f"day {day}",
                        published_at=start + timedelta(days=day),
                    )
                )
            session.commit()
        first = list_articles(factory, ArticleFilters(limit=2))
        second = list_articles(factory, ArticleFilters(limit=2, cursor=int(first["next_cursor"])))
        titles = [item["title"] for item in first["items"] + second["items"]]
        self.assertEqual(titles, ["day 4", "day 3", "day 2", "day 1"])
        self.assertIsNone(second["next_cursor"])

    def test_formatting_spans_match_the_readable_text(self) -> None:
        document = render_document(
            "<h2>Title</h2>\n<p>Some <strong>bold</strong> and\n <a href='/x'>a link</a>.</p>"
            "<ul><li>one</li><li><em>two</em></li></ul><pre>a\n  b</pre>"
            "<p>Run <pre>make</pre> now</p>",
            "https://example.org/post",
        )
        self.assertEqual(
            document.text,
            "Title\n\nSome bold and a link.\n\n• one\n• two\n\na\n  b\n\nRun make now",
        )
        quoted = {span.kind: document.text[span.start : span.end] for span in document.spans}
        self.assertEqual(
            quoted,
            {
                "heading": "Title",
                "bold": "bold",
                "link": "a link",
                "italic": "two",
                "pre": "a\n  b",
                "code": "make",
            },
        )
        self.assertIn(
            Span(
                document.text.index("a link"),
                document.text.index("."),
                "link",
                "https://example.org/x",
            ),
            document.spans,
        )

    def test_unsafe_links_are_not_exposed(self) -> None:
        document = render_document("<p><a href='javascript:alert(1)'>x</a></p>")
        self.assertEqual((document.text, document.spans), ("x", ()))

    def test_app_keys_are_private_and_environment_keys_win(self) -> None:
        config = AppConfig()
        store = KeyStore()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            store.set("openai", "stored-value")
            self.assertEqual(store.path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(resolve_key(config, "openai"), ("stored-value", "app"))
            self.assertNotIn("stored-value", str(provider_status(config)))
            with patch.dict(os.environ, {"OPENAI_API_KEY": "from-environment"}):
                self.assertEqual(resolve_key(config, "openai")[1], "environment")
            store.delete("openai")
            self.assertEqual(resolve_key(config, "openai"), ("", None))

    def test_fenced_scores_are_accepted(self) -> None:
        self.assertEqual(parse_score('```json\n{"score": 70}\n```'), 70)

    def test_keywords_match_whole_words(self) -> None:
        self.assertFalse(matches_keyword("the maintainers said", "ai"))
        self.assertTrue(matches_keyword("open ai models", "AI"))

    def test_multicast_and_mapped_private_addresses_are_rejected(self) -> None:
        for url in ("http://224.0.0.1/", "http://[::ffff:127.0.0.1]/", "http://10.0.0.1/"):
            with self.assertRaises(UnsafeUrlError):
                resolve_public_address(url)

    def test_requests_connect_to_the_validated_address(self) -> None:
        captured: list[httpx.Request] = []

        async def respond(request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(200, content=b"ok")

        fetcher = SafeFetcher(transport=httpx.MockTransport(respond))
        with patch("trackr.feeds.fetch.resolve_public_address", return_value="93.184.216.34"):
            asyncio.run(fetcher.get("https://news.example/feed", 10))
        self.assertEqual(captured[0].url.host, "93.184.216.34")
        self.assertEqual(captured[0].headers["host"], "news.example")
        self.assertEqual(captured[0].extensions["sni_hostname"], "news.example")

    def test_redirect_to_a_private_address_is_rejected(self) -> None:
        async def respond(request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

        fetcher = SafeFetcher(transport=httpx.MockTransport(respond))
        with self.assertRaises(FetchError):
            asyncio.run(fetcher.get("http://93.184.216.34/feed", 10))

    def test_ai_score_survives_the_next_ranking(self) -> None:
        now = datetime(2026, 12, 24, 12, tzinfo=UTC)
        factory = memory_factory()
        with factory() as session:
            article = Article(
                canonical_url="https://ai.example/a", url_hash="a" * 64, title="Story", score=91
            )
            session.add(article)
            session.flush()
            session.add(AIUsage(article_id=article.id, operation="rerank"))
            session.commit()
        rank_articles(factory, AppConfig(), now)
        with factory() as session:
            self.assertEqual(session.scalar(select(Article.score)), 91)

    def test_shared_links_count_as_repetition_across_languages(self) -> None:
        now = datetime.now(UTC) + timedelta(seconds=1)
        factory = memory_factory()
        with factory() as session:
            for index, language in enumerate(("en", "ja")):
                source = Source(name=language, url=f"https://{language}.example/feed", weight=0.0)
                session.add(source)
                session.flush()
                session.add(
                    Article(
                        source_id=source.id,
                        canonical_url=f"https://{language}.example/story",
                        url_hash=str(index) * 64,
                        title=f"Story {language}",
                        language=language,
                        html='<p><a href="https://kernel.example/release">release</a></p>',
                        published_at=now - timedelta(hours=72),
                    )
                )
            session.commit()
        tags = [TagConfig(name="none", keywords=[])]
        profile = ProfileConfig(id="linux", name="Linux", tags=tags)
        rank_articles(factory, AppConfig(profiles=[profile]), now)
        with factory() as session:
            self.assertEqual(list(session.scalars(select(Article.score))), [12, 12])

    def test_invalid_external_edit_keeps_the_last_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trackr.toml"
            path.write_text("[ranking]\nmin_score = 30\n", encoding="utf-8")
            store = ConfigStore(path)
            self.assertEqual(store.current().ranking.min_score, 30)
            path.write_text("[ranking", encoding="utf-8")
            os.utime(path, ns=(1, 1))
            self.assertEqual(store.current().ranking.min_score, 30)
            path.write_text("[ranking]\nmin_score = 40\n", encoding="utf-8")
            os.utime(path, ns=(2, 2))
            self.assertEqual(store.current().ranking.min_score, 40)

    def test_saved_configuration_stays_readable_by_the_host_group(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trackr.toml"
            path.write_text("", encoding="utf-8")
            store = ConfigStore(path)
            store.update({"providers": {"openai": {"api_key_env": "KEY"}}})
            store.update({"providers": {"openai": {"base_url": None}}})
            self.assertEqual(path.stat().st_mode & 0o777, 0o664)
