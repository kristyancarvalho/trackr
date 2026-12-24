from __future__ import annotations

import asyncio
import html
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import trafilatura
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.models import AppConfig, SourceConfig
from trackr.config.store import ConfigStore
from trackr.db.models import Article, PurgedUrl, Source
from trackr.feeds.canonical import canonicalize_url, url_hash
from trackr.feeds.fetch import FetchError, FetchResult, SafeFetcher
from trackr.feeds.parser import FeedItem, detect_language, parse_feed, sanitize_html, sanitize_text
from trackr.media.cache import ImageCache

logger = logging.getLogger("trackr.feeds")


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
        event_publisher: Callable[[str, dict[str, object]], None] | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.config_store = config_store
        self.fetcher = fetcher
        self.image_cache = image_cache
        self.event_publisher = event_publisher
        self._global_limit = asyncio.Semaphore(8)
        self._collection_lock = asyncio.Lock()
        self._host_locks: dict[str, asyncio.Lock] = {}

    async def collect_all(self) -> CollectionReport:
        async with self._collection_lock:
            config = self.config_store.current()
            self._global_limit = asyncio.Semaphore(config.collection.concurrent_requests)
            return await self._collect(config)

    async def _collect(self, config: AppConfig) -> CollectionReport:
        if self.fetcher is None:
            self.fetcher = SafeFetcher(timeout_seconds=config.collection.timeout_seconds)
        with self.session_factory() as session:
            source_rows = session.scalars(select(Source).where(Source.enabled.is_(True))).all()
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
            *(self._collect_source(source, config) for source in snapshots)
        )
        errors = tuple(name for name, error, count, unchanged in results if error is not None)
        report = CollectionReport(
            processed_sources=len(snapshots) - len(errors),
            collected_articles=sum(count for name, error, count, unchanged in results),
            unchanged_sources=sum(1 for name, error, count, unchanged in results if unchanged),
            failed_sources=errors,
        )
        if self.event_publisher is not None:
            self.event_publisher(
                "collection.finished",
                {
                    "processed_sources": report.processed_sources,
                    "collected_articles": report.collected_articles,
                    "failed_sources": list(report.failed_sources),
                },
            )
        return report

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
            items = parse_feed(result.body, snapshot.url)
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
        count = 0
        now = datetime.now(UTC)
        first_collection_cutoff = now - timedelta(days=config.collection.first_collection_days)
        for item in items:
            canonical = canonicalize_url(item.url)
            digest = url_hash(canonical)
            published_at = item.published_at
            if (
                snapshot.last_collected_at is None
                and published_at is not None
                and published_at < first_collection_cutoff
            ):
                continue
            with self.session_factory() as session:
                known_article = session.scalar(
                    select(Article.id).where(Article.canonical_url == canonical)
                )
                known_hash = session.scalar(
                    select(PurgedUrl.id).where(PurgedUrl.url_hash == digest)
                )
                if known_article is not None or known_hash is not None:
                    continue
            raw_html = item.html
            text = sanitize_text(trafilatura.extract(raw_html, output_format="txt") or item.summary)
            if not text:
                try:
                    page = await self._fetch(item.url, config.collection.max_response_bytes)
                    extracted = trafilatura.extract(
                        page.body.decode("utf-8", errors="replace"), output_format="html"
                    )
                    raw_html = extracted or ""
                    text = sanitize_text(trafilatura.extract(raw_html, output_format="txt") or "")
                except (FetchError, ValueError, OSError):
                    text = item.summary
            sanitized_html = sanitize_html(raw_html)
            if not sanitized_html and text:
                sanitized_html = f"<p>{html.escape(text)}</p>"
            language = detect_language(f"{item.title} {text}", snapshot.language)
            article = Article(
                source_id=snapshot.id,
                canonical_url=canonical,
                url_hash=digest,
                title=item.title,
                author=item.author,
                language=language,
                summary=item.summary,
                html=sanitized_html,
                text=text,
                published_at=published_at,
                collected_at=now,
            )
            with self.session_factory() as session:
                exists = session.scalar(
                    select(Article.id).where(Article.canonical_url == canonical)
                )
                if exists is not None:
                    continue
                session.add(article)
                try:
                    session.commit()
                except Exception:
                    session.rollback()
                    continue
            if self.image_cache is not None and item.image_urls:
                await self.image_cache.download_for_article(
                    self.session_factory,
                    article.id,
                    item.image_urls,
                    config.collection.max_image_bytes,
                )
            count += 1
        return count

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
