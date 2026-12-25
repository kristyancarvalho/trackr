from __future__ import annotations

import html
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any, cast
from urllib.parse import urljoin

import feedparser
import nh3
from langdetect import DetectorFactory, detect
from langdetect.lang_detect_exception import LangDetectException

from trackr.feeds.content import normalize_content
from trackr.feeds.document import render_document

ALLOWED_TAGS = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "div",
    "i",
    "img",
    "em",
    "figcaption",
    "figure",
    "h1",
    "h2",
    "h3",
    "h4",
    "hr",
    "li",
    "ol",
    "p",
    "pre",
    "strong",
    "ul",
}
ALLOWED_ATTRIBUTES = {"a": {"href", "title"}, "code": {"class"}, "img": {"src", "alt"}}
DISALLOWED_XML_DECLARATIONS = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
PARAGRAPH_PATTERN = re.compile(r"<p>(.*?)</p>", re.DOTALL)
DetectorFactory.seed = 0


@dataclass(frozen=True)
class FeedItem:
    title: str
    url: str
    author: str | None
    summary: str
    html: str
    published_at: datetime | None
    image_urls: tuple[str, ...]


class ArticleImageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.urls: list[str] = []
        self.social_urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag.casefold() == "img":
            source = attributes.get("src") or attributes.get("data-src")
            if source:
                self.urls.append(source)
        elif tag.casefold() == "meta" and attributes.get("property") == "og:image":
            content = attributes.get("content")
            if content:
                self.social_urls.append(content)


class FeedParseError(Exception):
    pass


def parse_feed(payload: bytes, feed_url: str | None = None) -> list[FeedItem]:
    if DISALLOWED_XML_DECLARATIONS.search(payload):
        raise FeedParseError("feed contains a forbidden XML declaration")
    parsed: Any = feedparser.parse(payload)
    candidates = (parse_entry(entry, feed_url or "") for entry in parsed.entries)
    entries = [item for item in candidates if item is not None]
    if getattr(parsed, "bozo", False) and not entries:
        raise FeedParseError(str(getattr(parsed, "bozo_exception", "invalid feed")))
    return entries


def parse_entry(entry: Any, feed_url: str) -> FeedItem | None:
    link = str(entry.get("link", "")).strip()
    title = str(entry.get("title", "")).strip()
    if not link or not title:
        return None
    raw_html = entry_html(entry)
    author = entry.get("author")
    return FeedItem(
        title=sanitize_text(title),
        url=urljoin(feed_url, link),
        author=sanitize_text(str(author)) if author else None,
        summary=sanitize_text(str(entry.get("summary", ""))),
        html=sanitize_html(raw_html, urljoin(feed_url, link)),
        published_at=parse_published(
            entry.get("published_parsed") or entry.get("updated_parsed")
        ),
        image_urls=entry_image_urls(entry, raw_html, feed_url),
    )


def entry_html(entry: Any) -> str:
    content = entry.get("content")
    if isinstance(content, list) and content and isinstance(content[0], dict):
        value = str(content[0].get("value", ""))
        if value:
            return value
    return str(entry.get("summary", ""))


def entry_image_urls(entry: Any, raw_html: str, feed_url: str) -> tuple[str, ...]:
    parser = ArticleImageParser()
    parser.feed(raw_html)
    media = [
        str(item["url"])
        for item in entry.get("media_content", [])
        if isinstance(item, dict) and item.get("url")
    ]
    return tuple(dict.fromkeys(urljoin(feed_url, value) for value in [*parser.urls, *media]))


def page_image_urls(page_html: str, page_url: str) -> tuple[str, ...]:
    parser = ArticleImageParser()
    parser.feed(page_html)
    return tuple(urljoin(page_url, value) for value in parser.social_urls[:1])


def code_class_only(tag: str, attribute: str, value: str) -> str | None:
    if tag == "code" and attribute == "class" and not value.startswith("language-"):
        return None
    return value


def sanitize_html(
    value: str, base_url: str = "", languages: Mapping[str, str] | None = None
) -> str:
    return nh3.clean(
        normalize_content(value, base_url, languages),
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        attribute_filter=code_class_only,
        url_schemes={"http", "https", "mailto"},
        strip_comments=True,
    )


def sanitize_text(value: str) -> str:
    return html.unescape(nh3.clean(value, tags=set(), strip_comments=True)).strip()


def translation_text(value: str) -> str:
    if "<img" in value or "<pre" in value:
        return render_document(value).text
    paragraphs = [html.unescape(part) for part in PARAGRAPH_PATTERN.findall(value)]
    return "\n\n".join(paragraphs) if paragraphs else sanitize_text(value)


def parse_published(value: Any) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime(*value[:6]).replace(tzinfo=UTC)
    except (TypeError, ValueError, OverflowError):
        return None


def detect_language(text: str, fallback: str) -> str:
    if len(text.strip()) < 30:
        return fallback
    try:
        return cast(str, detect(text)).split("-")[0]
    except LangDetectException:
        return fallback
