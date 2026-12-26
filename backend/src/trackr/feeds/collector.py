from __future__ import annotations

import asyncio
import html
import logging
import re
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import trafilatura
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from trafilatura.utils import decode_file

from trackr.config.models import AppConfig, SourceConfig
from trackr.config.store import ConfigStore
from trackr.db.models import Article, ProfileSource, PurgedUrl, Source
from trackr.feeds.canonical import canonicalize_url, url_hash
from trackr.feeds.content import code_languages
from trackr.feeds.document import Document, plain_text, render_document
from trackr.feeds.fetch import FetchError, FetchResult, SafeFetcher
from trackr.feeds.parser import (
    FeedItem,
    detect_language,
    page_image_urls,
    parse_feed,
    sanitize_html,
)
from trackr.media.cache import ImageCache
from trackr.profiles.membership import sync_membership

logger = logging.getLogger("trackr.feeds")
FULL_TEXT_THRESHOLD = 1500
MAX_IMAGES_PER_ARTICLE = 20
ACTIVE_SOURCES = 4
MINIMUM_SUMMARY_WORDS = 8
SUMMARY_MATCH_RATIO = 0.3
SUMMARY_WORD_PATTERN = re.compile(r"\w{5,}")


@dataclass(frozen=True)
class ItemContent:
    html: str
    text: str
    image_urls: tuple[str, ...]


@dataclass(frozen=True)
class SourceSnapshot:
    id: int
    name: str
    url: str
    language: str
    last_collected_at: datetime | None
    etag: str | None
    last_modified: str | None


@dataclass(frozen=True)
class CollectionReport:
    processed_sources: int
    collected_articles: int
    unchanged_sources: int
    failed_sources: tuple[str, ...]


def seed_sources(session_factory: sessionmaker[Session], config_store: ConfigStore) -> int:
    sources = config_store.all_sources()
    created = 0
    with session_factory() as session:
        for configured in sources:
            source = session.scalar(select(Source).where(Source.url == str(configured.url)))
            if source is None:
                source = session.scalar(select(Source).where(Source.name == configured.name))
            if source is None:
                session.add(source_from_config(configured))
                created += 1
                continue
            source.name = configured.name
            source.url = str(configured.url)
            source.language = configured.language
            source.category = configured.category
            source.weight = configured.weight
            source.enabled = configured.enabled
        configured_names = {configured.name for configured in sources}
        for source in session.scalars(select(Source)):
            if source.name not in configured_names:
                source.enabled = False
        session.flush()
        sync_membership(session, config_store.current(), config_store.catalog_names())
        session.commit()
    return created


def source_from_config(config: SourceConfig) -> Source:
    return Source(
        name=config.name,
        url=str(config.url),
        language=config.language,
        category=config.category,
        weight=config.weight,
        enabled=config.enabled,
    )


class FeedCollector:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        config_store: ConfigStore,
        fetcher: SafeFetcher | None = None,
        image_cache: ImageCache | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.config_store = config_store
        self.fetcher = fetcher
        self.image_cache = image_cache
        self._global_limit = asyncio.Semaphore(8)
        self._collection_lock = asyncio.Lock()
        self._active_sources = asyncio.Semaphore(ACTIVE_SOURCES)
        self._host_locks: dict[str, asyncio.Lock] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    async def collect_all(self) -> CollectionReport:
        future = asyncio.run_coroutine_threadsafe(self._collect_exclusively(), self._background())
        return await asyncio.wrap_future(future)

    def _background(self) -> asyncio.AbstractEventLoop:
        if self._loop is None:
            self._loop = asyncio.new_event_loop()
            threading.Thread(target=self._loop.run_forever, daemon=True).start()
        return self._loop

    async def _collect_exclusively(self) -> CollectionReport:
        async with self._collection_lock:
            config = self.config_store.current()
            self._global_limit = asyncio.Semaphore(config.collection.concurrent_requests)
            self._active_sources = asyncio.Semaphore(ACTIVE_SOURCES)
            return await self._collect(config)

    async def _collect(self, config: AppConfig) -> CollectionReport:
        if self.fetcher is None:
            self.fetcher = SafeFetcher(timeout_seconds=config.collection.timeout_seconds)
        with self.session_factory() as session:
            source_rows = session.scalars(
                select(Source).where(
                    Source.enabled.is_(True),
                    Source.id.in_(select(ProfileSource.source_id)),
                )
            ).all()
            snapshots = [
                SourceSnapshot(
                    id=source.id,
                    name=source.name,
                    url=source.url,
                    language=source.language,
                    last_collected_at=source.last_collected_at,
                    etag=source.etag,
                    last_modified=source.last_modified,
                )
                for source in source_rows
            ]
        results = await asyncio.gather(
            *(self._collect_in_turn(source, config) for source in snapshots)
        )
        errors = tuple(name for name, error, count, unchanged in results if error is not None)
        return CollectionReport(
            processed_sources=len(snapshots) - len(errors),
            collected_articles=sum(count for name, error, count, unchanged in results),
            unchanged_sources=sum(1 for name, error, count, unchanged in results if unchanged),
            failed_sources=errors,
        )

    async def _collect_in_turn(
        self,
        snapshot: SourceSnapshot,
        config: AppConfig,
    ) -> tuple[str, str | None, int, bool]:
        async with self._active_sources:
            return await self._collect_source(snapshot, config)

    async def _collect_source(
        self,
        snapshot: SourceSnapshot,
        config: AppConfig,
    ) -> tuple[str, str | None, int, bool]:
        try:
            if self.fetcher is None:
                raise RuntimeError("collector fetcher is not initialized")
            result = await self._fetch(
                snapshot.url,
                config.collection.max_response_bytes,
                snapshot.etag,
                snapshot.last_modified,
            )
            if result.not_modified:
                self._update_source(snapshot.id, result.etag, result.last_modified, None)
                return snapshot.name, None, 0, True
            items = await asyncio.to_thread(parse_feed, result.body, snapshot.url)
            collected = await self._save_items(snapshot, items, config)
            self._update_source(snapshot.id, result.etag, result.last_modified, None)
            return snapshot.name, None, collected, False
        except Exception as error:
            message = str(error)[:1000]
            self._update_source(snapshot.id, snapshot.etag, snapshot.last_modified, message)
            logger.warning("source collection failed for %s: %s", snapshot.name, message)
            return snapshot.name, message, 0, False

    async def _fetch(
        self,
        url: str,
        max_bytes: int,
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> FetchResult:
        if self.fetcher is None:
            raise RuntimeError("collector fetcher is not initialized")
        hostname = (urlsplit(url).hostname or "").casefold()
        lock = self._host_locks.setdefault(hostname, asyncio.Lock())
        async with self._global_limit:
            async with lock:
                return await self.fetcher.get(url, max_bytes, etag, last_modified)

    async def _save_items(
        self, snapshot: SourceSnapshot, items: list[FeedItem], config: AppConfig
    ) -> int:
        now = datetime.now(UTC)
        count = 0
        for item in items:
            count += await self._save_item(snapshot, item, config, now)
        return count

    async def _save_item(
        self, snapshot: SourceSnapshot, item: FeedItem, config: AppConfig, now: datetime
    ) -> bool:
        try:
            canonical = canonicalize_url(item.url)
        except ValueError:
            return False
        if is_too_old(item.published_at, snapshot, config, now) or self._is_known(canonical):
            return False
        content = await self._content(item, config)
        article = Article(
            source_id=snapshot.id,
            canonical_url=canonical,
            url_hash=url_hash(canonical),
            title=item.title,
            author=item.author,
            language=detect_language(f"{item.title} {plain_text(content.text)}", snapshot.language),
            summary=item.summary,
            html=content.html,
            text=content.text,
            published_at=item.published_at,
            collected_at=now,
        )
        if not self._insert(article):
            return False
        if self.image_cache is not None and content.image_urls:
            await self.image_cache.download_for_article(
                self.session_factory,
                article.id,
                content.image_urls[:MAX_IMAGES_PER_ARTICLE],
                config.collection.max_image_bytes,
            )
        return True

    async def _content(self, item: FeedItem, config: AppConfig) -> ItemContent:
        sanitized = sanitize_html(item.html, item.url)
        document = render_document(sanitized, item.url)
        text = document.text if document.plain else item.summary
        image_urls = item.image_urls
        short = len(plain_text(text)) < FULL_TEXT_THRESHOLD
        page, address = "", item.url
        if short or not image_urls:
            page, address = await self.fetch_page(item.url, config)
        if short:
            extracted = await asyncio.to_thread(extract_content, page, address)
            found = render_document(extracted, address)
            if len(found.plain) > len(plain_text(text)) and matches_summary(
                found.plain, item.summary
            ):
                sanitized, document, text = extracted, found, found.text
        if not document.plain and text:
            sanitized = f"<p>{html.escape(text)}</p>"
            document = render_document(sanitized)
            text = document.text
        image_urls = tuple(
            dict.fromkeys(
                [*page_image_urls(page, address), *inline_images(document), *image_urls]
            )
        )
        return ItemContent(sanitized, text, image_urls)

    async def fetch_page(self, url: str, config: AppConfig) -> tuple[str, str]:
        try:
            page = await self._fetch(url, config.collection.max_response_bytes)
        except FetchError:
            return "", url
        return decode_page(page.body), page.url or url

    def _is_known(self, canonical: str) -> bool:
        with self.session_factory() as session:
            article = session.scalar(select(Article.id).where(Article.canonical_url == canonical))
            purged = session.scalar(
                select(PurgedUrl.id).where(PurgedUrl.url_hash == url_hash(canonical))
            )
        return article is not None or purged is not None

    def _insert(self, article: Article) -> bool:
        with self.session_factory() as session:
            session.add(article)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                return False
        return True

    def _update_source(
        self,
        source_id: int,
        etag: str | None,
        last_modified: str | None,
        error: str | None,
    ) -> None:
        with self.session_factory() as session:
            source = session.get(Source, source_id)
            if source is None:
                return
            source.etag = etag
            source.last_modified = last_modified
            source.last_error = error
            if error is None:
                source.last_collected_at = datetime.now(UTC)
            source.updated_at = datetime.now(UTC)
            session.commit()


def is_too_old(
    published_at: datetime | None,
    snapshot: SourceSnapshot,
    config: AppConfig,
    now: datetime,
) -> bool:
    if published_at is None:
        return False
    days = (
        config.collection.first_collection_days
        if snapshot.last_collected_at is None
        else config.retention.purged_hash_days
    )
    return published_at < now - timedelta(days=days)


def matches_summary(page_text: str, summary: str) -> bool:
    words = set(SUMMARY_WORD_PATTERN.findall(summary.casefold()))
    if len(words) < MINIMUM_SUMMARY_WORDS:
        return True
    haystack = page_text.casefold()
    found = sum(word in haystack for word in words)
    return found >= len(words) * SUMMARY_MATCH_RATIO


def decode_page(body: bytes) -> str:
    return str(decode_file(body))


def extract_page(page: str, url: str = "") -> str:
    if not page:
        return ""
    extracted = trafilatura.extract(
        page,
        url=url or None,
        output_format="html",
        include_comments=False,
        include_formatting=True,
        include_images=True,
        include_links=True,
    )
    return extracted or ""


def extract_content(page: str, url: str) -> str:
    return sanitize_html(extract_page(page, url), url, code_languages(page))


def inline_images(document: Document) -> list[str]:
    return [span.href for span in document.spans if span.kind == "image" and span.href]
