import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from PIL import Image as PillowImage
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from trackr.config.store import ConfigStore
from trackr.db.models import Article, Base, Image, ProfileSource, Source
from trackr.feeds.canonical import canonicalize_url, url_hash
from trackr.feeds.collector import FeedCollector
from trackr.feeds.fetch import FetchError, SafeFetcher
from trackr.feeds.parser import FeedParseError, parse_feed, sanitize_html
from trackr.feeds.security import UnsafeUrlError, resolve_public_address
from trackr.media.cache import ImageCache, ImageCacheError

PUBLIC_ADDRESS = "93.184.216.34"
FEED = (
    b'<?xml version="1.0" encoding="utf-8"?>'
    b'<rss version="2.0"><channel><title>Fixture</title><item>'
    b"<title>Kernel update</title>"
    b"<link>https://news.example/kernel?utm_source=test</link>"
    b"<description><![CDATA[<p>The Linux kernel project published a new release "
    b"with several important updates for users and maintainers.</p>]]></description>"
    b"<pubDate>Wed, 23 Dec 2026 12:00:00 GMT</pubDate>"
    b"</item></channel></rss>"
)


def follow_all(session: Session) -> None:
    session.add_all(
        ProfileSource(profile="linux", source_id=identifier)
        for identifier in session.scalars(select(Source.id))
    )


class FeedUtilityTests(unittest.TestCase):
    def test_canonical_url_removes_tracking_and_hashes_stably(self) -> None:
        canonical = canonicalize_url("HTTPS://Example.org:443/story?utm_source=feed&b=2&a=1#top")
        self.assertEqual(canonical, "https://example.org/story?a=1&b=2")
        self.assertEqual(url_hash(canonical), url_hash(canonical))

    def test_html_is_sanitized(self) -> None:
        clean = sanitize_html(
            "<p>Safe <strong>text</strong><script>alert(1)</script>"
            '<a href="javascript:alert(1)">link</a></p>'
        )
        self.assertIn("<strong>text</strong>", clean)
        self.assertNotIn("script", clean)
        self.assertNotIn("javascript:", clean)

    def test_external_entities_are_rejected(self) -> None:
        payload = (
            b'<!DOCTYPE feed [<!ENTITY x "bad">]>'
            b"<rss><channel><item><title>&x;</title></item></channel></rss>"
        )
        with self.assertRaises(FeedParseError):
            parse_feed(payload)

    def test_private_urls_are_rejected(self) -> None:
        with self.assertRaises(UnsafeUrlError):
            resolve_public_address("http://127.0.0.1/private")
        with self.assertRaises(UnsafeUrlError):
            resolve_public_address("file:///etc/passwd")

    def test_feed_image_urls_are_resolved_against_feed_url(self) -> None:
        payload = (
            b"<rss><channel><item><title>Image story</title><link>/story</link>"
            b"<description><![CDATA[<p>Story text with enough detail to extract.</p>"
            b'<img src="/image.png">]]></description></item></channel></rss>'
        )
        items = parse_feed(payload, "https://news.example/feed.xml")
        self.assertEqual(items[0].url, "https://news.example/story")
        self.assertEqual(items[0].image_urls, ("https://news.example/image.png",))

    def test_image_cache_validates_contents_and_stores_locally(self) -> None:
        image_bytes = io.BytesIO()
        PillowImage.new("RGB", (64, 48), color="white").save(image_bytes, format="PNG")
        image_payload = image_bytes.getvalue()

        async def respond(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=image_payload, request=request)

        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine(
                "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
            )
            Base.metadata.create_all(engine)
            factory = sessionmaker(bind=engine, expire_on_commit=False)
            with factory() as session:
                article = Article(
                    canonical_url="https://news.example/story",
                    url_hash="a" * 64,
                    title="Image story",
                )
                session.add(article)
                session.commit()
                article_id = article.id
            image_cache = ImageCache(
                Path(directory), SafeFetcher(transport=httpx.MockTransport(respond))
            )
            with patch("trackr.feeds.fetch.resolve_public_address", return_value=PUBLIC_ADDRESS):
                count = asyncio.run(
                    image_cache.download_for_article(
                        factory, article_id, ["https://news.example/image"], 100_000
                    )
                )
            with factory() as session:
                image = session.scalar(select(Image))
            self.assertEqual(count, 1)
            if image is None:
                self.fail("image cache did not store an image row")
            self.assertEqual(image.media_type, "image/png")
            self.assertTrue(image_cache.resolve(image.file_path).is_file())
            engine.dispose()

    def test_image_cache_rejects_svg_and_non_image_data(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            image_cache = ImageCache(Path(directory))
            with self.assertRaises(ImageCacheError):
                image_cache._inspect(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>")

    def test_fetcher_enforces_response_limit_without_network_access(self) -> None:
        async def scenario() -> None:
            async def respond(request: httpx.Request) -> httpx.Response:
                return httpx.Response(200, content=b"four", request=request)

            fetcher = SafeFetcher(transport=httpx.MockTransport(respond))
            with patch("trackr.feeds.fetch.resolve_public_address", return_value=PUBLIC_ADDRESS):
                with self.assertRaises(FetchError):
                    await fetcher.get("https://news.example/feed", max_bytes=3)

        asyncio.run(scenario())

    def test_collector_stores_fixture_feed_article(self) -> None:
        async def respond(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, content=FEED, headers={"etag": "fixture-v1"}, request=request
            )

        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "trackr.toml"
            config_path.write_text("[collection]\ninterval_minutes = 30\n", encoding="utf-8")
            config_store = ConfigStore(config_path)
            engine = create_engine(
                "sqlite://",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            Base.metadata.create_all(engine)
            factory = sessionmaker(bind=engine, expire_on_commit=False)
            with factory() as session:
                session.add(
                    Source(
                        name="Fixture",
                        url="https://news.example/feed",
                        language="en",
                        category="news",
                        weight=1.0,
                        enabled=True,
                    )
                )
                session.flush()
                follow_all(session)
                session.commit()
            fetcher = SafeFetcher(transport=httpx.MockTransport(respond))
            collector = FeedCollector(factory, config_store, fetcher)
            with patch("trackr.feeds.fetch.resolve_public_address", return_value=PUBLIC_ADDRESS):
                report = asyncio.run(collector.collect_all())
            with factory() as session:
                article = session.scalar(select(Article).where(Article.title == "Kernel update"))
            self.assertEqual(report.collected_articles, 1, report.failed_sources)
            self.assertEqual(report.failed_sources, ())
            self.assertIsNotNone(article)
            if article is None:
                self.fail("collector did not store the fixture article")
            self.assertEqual(article.url_hash, url_hash("https://news.example/kernel"))
            engine.dispose()

    def test_failed_first_collection_does_not_mark_source_as_collected(self) -> None:
        async def respond(request: httpx.Request) -> httpx.Response:
            return httpx.Response(503, request=request)

        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "trackr.toml"
            config_path.write_text("[collection]\ninterval_minutes = 30\n", encoding="utf-8")
            config_store = ConfigStore(config_path)
            engine = create_engine(
                "sqlite://",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
            Base.metadata.create_all(engine)
            factory = sessionmaker(bind=engine, expire_on_commit=False)
            with factory() as session:
                source = Source(
                    name="Fixture",
                    url="https://news.example/feed",
                    language="en",
                    category="news",
                    weight=1.0,
                    enabled=True,
                )
                session.add(source)
                session.flush()
                follow_all(session)
                session.commit()
                source_id = source.id
            collector = FeedCollector(
                factory, config_store, SafeFetcher(transport=httpx.MockTransport(respond))
            )
            with patch("trackr.feeds.fetch.resolve_public_address", return_value=PUBLIC_ADDRESS):
                report = asyncio.run(collector.collect_all())
            with factory() as session:
                source_after_failure = session.get(Source, source_id)
            self.assertEqual(len(report.failed_sources), 1)
            if source_after_failure is None:
                self.fail("collector removed the fixture source")
            self.assertIsNone(source_after_failure.last_collected_at)
            self.assertIsNotNone(source_after_failure.last_error)
            engine.dispose()

    def test_collector_respects_configured_concurrency_limit(self) -> None:
        async def scenario() -> int:
            active = 0
            maximum_active = 0

            async def respond(request: httpx.Request) -> httpx.Response:
                nonlocal active, maximum_active
                active += 1
                maximum_active = max(maximum_active, active)
                await asyncio.sleep(0.01)
                active -= 1
                return httpx.Response(200, content=FEED, request=request)

            with tempfile.TemporaryDirectory() as directory:
                config_path = Path(directory) / "trackr.toml"
                config_path.write_text(
                    "[collection]\ninterval_minutes = 30\nconcurrent_requests = 1\n",
                    encoding="utf-8",
                )
                config_store = ConfigStore(config_path)
                engine = create_engine(
                    "sqlite://",
                    connect_args={"check_same_thread": False},
                    poolclass=StaticPool,
                )
                Base.metadata.create_all(engine)
                factory = sessionmaker(bind=engine, expire_on_commit=False)
                with factory() as session:
                    session.add_all(
                        Source(
                            name=f"Fixture {index}",
                            url=f"https://news{index}.example/feed",
                            language="en",
                            category="news",
                            weight=1.0,
                            enabled=True,
                        )
                        for index in range(3)
                    )
                    session.flush()
                    follow_all(session)
                    session.commit()
                collector = FeedCollector(
                    factory,
                    config_store,
                    SafeFetcher(transport=httpx.MockTransport(respond)),
                )
                with patch(
                    "trackr.feeds.fetch.resolve_public_address", return_value=PUBLIC_ADDRESS
                ):
                    await collector.collect_all()
                engine.dispose()
            return maximum_active

        self.assertEqual(asyncio.run(scenario()), 1)


if __name__ == "__main__":
    unittest.main()
