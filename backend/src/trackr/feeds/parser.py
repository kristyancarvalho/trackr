from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any, cast
from urllib.parse import urljoin

import feedparser
import nh3
import trafilatura
from langdetect import detect
from langdetect.lang_detect_exception import LangDetectException

ALLOWED_TAGS = {
    "a",
    "blockquote",
    "br",
    "code",
    "em",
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
ALLOWED_ATTRIBUTES = {"a": {"href", "title"}}
DISALLOWED_XML_DECLARATIONS = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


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

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() != "img":
            return
        attributes = dict(attrs)
        source = attributes.get("src") or attributes.get("data-src")
        if source:
            self.urls.append(source)


class FeedParseError(Exception):
    pass


def parse_feed(payload: bytes, feed_url: str | None = None) -> list[FeedItem]:
    if DISALLOWED_XML_DECLARATIONS.search(payload):
        raise FeedParseError("feed contains a forbidden XML declaration")
    parsed: Any = feedparser.parse(payload)
    entries: list[FeedItem] = []
    for entry in parsed.entries:
        link = str(entry.get("link", "")).strip()
        if feed_url:
            link = urljoin(feed_url, link)
        title = str(entry.get("title", "")).strip()
        if not link or not title:
            continue
        raw_html = ""
        content = entry.get("content")
        if isinstance(content, list) and content and isinstance(content[0], dict):
            raw_html = str(content[0].get("value", ""))
        if not raw_html:
            raw_html = str(entry.get("summary", ""))
        image_parser = ArticleImageParser()
        image_parser.feed(raw_html)
        image_urls = [
            urljoin(feed_url, value) if feed_url else value for value in image_parser.urls
        ]
        for media in entry.get("media_content", []):
            if isinstance(media, dict) and media.get("url"):
                source = str(media["url"])
                image_urls.append(urljoin(feed_url, source) if feed_url else source)
        summary = sanitize_text(str(entry.get("summary", "")))
        extracted = (
            trafilatura.extract(raw_html, output_format="html", include_comments=False)
            if raw_html
            else None
        )
        sanitized_html = sanitize_html(extracted or raw_html)
        published_at = parse_published(entry.get("published_parsed") or entry.get("updated_parsed"))
        author_value = entry.get("author")
        entries.append(
            FeedItem(
                title=sanitize_text(title),
                url=link,
                author=sanitize_text(str(author_value)) if author_value else None,
                summary=summary,
                html=sanitized_html,
                published_at=published_at,
                image_urls=tuple(dict.fromkeys(image_urls)),
            )
        )
    if getattr(parsed, "bozo", False) and not entries:
        raise FeedParseError(str(getattr(parsed, "bozo_exception", "invalid feed")))
    return entries


def sanitize_html(value: str) -> str:
    return nh3.clean(
        value,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes={"http", "https", "mailto"},
        strip_comments=True,
    )


def sanitize_text(value: str) -> str:
    return nh3.clean(value, tags=set(), strip_comments=True).strip()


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
        return cast(str, detect(text))
    except LangDetectException:
        return fallback
