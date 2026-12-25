import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from PIL import Image as PillowImage
from sqlalchemy import select

from trackr.ai.segments import CODE, IMAGE, PROSE, merge, segment_article, segments_html
from trackr.ai.service import AIService
from trackr.articles.reprocess import Reprocessor
from trackr.articles.service import serialize_article
from trackr.config.models import AppConfig
from trackr.config.store import ConfigStore
from trackr.db.models import Article, Base, Highlight, Image
from trackr.db.session import create_database_engine, create_session_factory
from trackr.feeds.collector import FeedCollector, extract_content
from trackr.feeds.document import IMAGE_MARK, render_document
from trackr.feeds.fetch import SafeFetcher
from trackr.feeds.highlight import highlight
from trackr.feeds.parser import sanitize_html, translation_text
from trackr.media.cache import ImageCache

PUBLIC_ADDRESS = "93.184.216.34"
BASE = "https://news.example/post/story"
PARAGRAPH = "This paragraph has enough ordinary words to be kept as the main content of the page. "
PAGE = f"""<html><head><title>Story</title></head><body><article>
<h1>Story</h1><p>First. {PARAGRAPH}</p>
<figure><img src="/one.png" alt="one" width="800" height="600"></figure>
<p>Second. {PARAGRAPH} Run <code>ls -l</code> now.</p>
<img data-src="https://news.example/two.png" src="data:image/gif;base64,R0lGOD" alt="two">
<pre><code class="language-python">def total(values):
    return sum(values)  # sum</code></pre>
<p>Third. {PARAGRAPH}</p>
<p><img src="three.png"></p>
<pre><code>sudo apt update
sudo apt upgrade</code></pre>
<p>Fourth. {PARAGRAPH}</p>
</article></body></html>"""


class ContentTests(unittest.TestCase):
    def test_images_and_code_keep_their_place(self) -> None:
        document = render_document(extract_content(PAGE, BASE), BASE)
        images = [span.href for span in document.spans if span.kind == "image"]
        self.assertEqual(
            images,
            [
                "https://news.example/one.png",
                "https://news.example/two.png",
                "https://news.example/post/three.png",
            ],
        )
        text = document.text
        order = [text.index(word) for word in ("First.", "Second.", "def total", "Third.")]
        self.assertEqual(order, sorted(order))
        first_image = next(span for span in document.spans if span.kind == "image")
        self.assertEqual(text[first_image.start : first_image.end], IMAGE_MARK)
        self.assertTrue(text.index("First.") < first_image.start < text.index("Second."))
        blocks = [span for span in document.spans if span.kind == "pre"]
        self.assertEqual(
            [text[span.start : span.end] for span in blocks],
            [
                "def total(values):\n    return sum(values)  # sum",
                "sudo apt update\nsudo apt upgrade",
            ],
        )
        self.assertEqual(blocks[0].language, "python")
        self.assertIn("Run ls -l now.", text)
        self.assertNotIn(IMAGE_MARK, document.plain)

    def test_loose_and_nested_blocks_become_inline_or_single_code(self) -> None:
        markup = sanitize_html(
            "<pre>apt-cache policy anacron</pre> command.<p></p>"
            "<pre><pre>a\n  b</pre></pre>"
        )
        document = render_document(markup)
        self.assertEqual(document.text, "apt-cache policy anacron command.\n\na\n  b")
        self.assertEqual([span.kind for span in document.spans], ["code", "pre"])

    def test_tracking_pixels_are_dropped(self) -> None:
        clean = sanitize_html('<p>Text<img src="/pixel.gif" width="1" height="1"></p>', BASE)
        self.assertNotIn("<img", clean)

    def test_highlighting_uses_the_language_or_recognizes_commands(self) -> None:
        kinds = {kind for _, _, kind in highlight("def a():\n    return 'x'  # y", "python")}
        self.assertTrue({"keyword", "string", "comment", "name"} <= kinds)
        self.assertTrue(highlight("sudo apt install trackr # now", None))
        self.assertEqual(highlight("Some output without a known command", None), [])
        self.assertEqual(highlight("anything", "not-a-language"), [])
        session = "$ sbx ls\nSANDBOX AGENT\nzed claude"
        self.assertEqual([session[a:b] for a, b, _ in highlight(session, "console")], ["sbx"])

    def test_translation_segments_protect_code_and_images(self) -> None:
        markup = extract_content(PAGE, BASE)
        document = render_document(markup)
        segments = segment_article(markup, document.text)
        self.assertEqual(sum(segment.kind == IMAGE for segment in segments), 3)
        self.assertEqual(sum(segment.kind == CODE for segment in segments), 2)
        prose = [segment.value for segment in segments if segment.kind == PROSE]
        self.assertFalse(any("def total" in value for value in prose))
        rebuilt = segments_html(merge(segments, [f"pt {value}" for value in prose]))
        text = translation_text(rebuilt)
        self.assertEqual(text, render_document(rebuilt).text)
        self.assertIn("def total(values):\n    return sum(values)", text)
        self.assertEqual(text.count(IMAGE_MARK), 3)


class StoredContentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.engine = create_database_engine(f"sqlite:///{root / 'content.sqlite3'}")
        Base.metadata.create_all(self.engine)
        self.session_factory = create_session_factory(self.engine)
        picture = io.BytesIO()
        PillowImage.new("RGB", (640, 400), color="white").save(picture, format="PNG")

        async def respond(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith((".png", ".gif")):
                return httpx.Response(200, content=picture.getvalue(), request=request)
            return httpx.Response(200, content=PAGE.encode(), request=request)

        fetcher = SafeFetcher(transport=httpx.MockTransport(respond))
        self.config = AppConfig.model_validate({})
        self.image_cache = ImageCache(root / "media", fetcher)
        store = ConfigStore(root / "trackr.toml")
        collector = FeedCollector(self.session_factory, store, fetcher, self.image_cache)
        self.reprocessor = Reprocessor(
            self.session_factory, self.config, collector, self.image_cache
        )

    def tearDown(self) -> None:
        self.engine.dispose()
        self.directory.cleanup()

    def add(self, key: str, highlighted: bool = False) -> int:
        with self.session_factory() as session:
            article = Article(
                canonical_url=f"{BASE}{key}",
                url_hash=key * 64,
                title="Story",
                html="<p>Old</p>",
                text="Old",
            )
            session.add(article)
            session.flush()
            if highlighted:
                session.add(
                    Highlight(article_id=article.id, start=0, end=3, quoted_text="Old", context="")
                )
            session.commit()
            return article.id

    async def test_reprocessing_places_images_and_leaves_highlighted_articles(self) -> None:
        plain, marked = self.add("a"), self.add("b", highlighted=True)
        with patch("trackr.feeds.fetch.resolve_public_address", return_value=PUBLIC_ADDRESS):
            report = await self.reprocessor.run()
        self.assertEqual((report.updated, report.kept, report.protected), (1, 0, 1))
        with self.session_factory() as session:
            article = session.get(Article, plain)
            untouched = session.get(Article, marked)
            if article is None or untouched is None:
                self.fail("articles disappeared")
            self.assertEqual(untouched.text, "Old")
            self.assertEqual(len(session.scalars(select(Image)).all()), 3)
            payload = serialize_article(article, True)
        images = [span["href"] for span in payload["spans"] if span["kind"] == "image"]
        self.assertEqual(len(images), 3)
        self.assertEqual(images[0], "")
        self.assertTrue(all(value.startswith("/media/") for value in images[1:]))
        self.assertIn("keyword", {span["kind"] for span in payload["spans"]})

    async def test_translation_keeps_code_and_images(self) -> None:
        identifier = self.add("c")
        with patch("trackr.feeds.fetch.resolve_public_address", return_value=PUBLIC_ADDRESS):
            await self.reprocessor.run()

        async def respond(request: httpx.Request) -> httpx.Response:
            prompt = json.loads(request.content)["messages"][1]["content"]
            self.assertNotIn("def total", prompt)
            self.assertNotIn(IMAGE_MARK, prompt)
            if "Paragraphs: " in prompt:
                values = json.loads(prompt.split("Paragraphs: ", 1)[1])
                content = json.dumps([f"pt {value}" for value in values])
            else:
                content = "Titulo"
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

        config = AppConfig.model_validate(
            {"translation": {"provider": "openai", "model": "fixture/model"}}
        )
        service = AIService(self.session_factory, config, httpx.MockTransport(respond))
        events: list[dict[str, object]] = []
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-token"}):
            translation, _ = await service.translate(identifier, "pt-BR", events.append)
        text = str(translation["text"])
        self.assertIn("def total(values):\n    return sum(values)", text)
        self.assertEqual(text.count(IMAGE_MARK), 3)
        self.assertIn("image", str(translation["spans"]))
        self.assertNotIn(IMAGE_MARK, str(events[-1]["preview"]))
