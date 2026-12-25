from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.models import AppConfig
from trackr.config.store import ConfigStore
from trackr.db.models import Article
from trackr.db.session import create_database_engine, create_session_factory
from trackr.feeds.collector import (
    MAX_IMAGES_PER_ARTICLE,
    FeedCollector,
    extract_content,
    inline_images,
    matches_summary,
)
from trackr.feeds.document import plain_text, render_document
from trackr.feeds.fetch import SafeFetcher
from trackr.media.cache import ImageCache

KEPT_LENGTH_RATIO = 0.8
PARALLEL_ARTICLES = 6


@dataclass(frozen=True)
class Candidate:
    id: int
    url: str
    summary: str
    text: str


@dataclass(frozen=True)
class ReprocessReport:
    updated: int
    kept: int
    protected: int


class Reprocessor:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        config: AppConfig,
        collector: FeedCollector,
        image_cache: ImageCache | None,
    ) -> None:
        self.session_factory = session_factory
        self.config = config
        self.collector = collector
        self.image_cache = image_cache

    def candidates(self) -> tuple[list[Candidate], int]:
        with self.session_factory() as session:
            articles = session.scalars(select(Article)).all()
            chosen = [
                Candidate(article.id, article.canonical_url, article.summary or "", article.text)
                for article in articles
                if not article.highlights and not article.translations
            ]
            return chosen, len(articles) - len(chosen)

    async def run(self) -> ReprocessReport:
        chosen, protected = self.candidates()
        limit = asyncio.Semaphore(PARALLEL_ARTICLES)

        async def bounded(candidate: Candidate) -> bool:
            async with limit:
                try:
                    return await self.reprocess(candidate)
                except Exception as error:
                    logging.warning("article %s was kept: %s", candidate.id, error)
                    return False

        results = await asyncio.gather(*(bounded(candidate) for candidate in chosen))
        updated = sum(results)
        return ReprocessReport(updated, len(results) - updated, protected)

    async def reprocess(self, candidate: Candidate) -> bool:
        page, address = await self.collector.fetch_page(candidate.url, self.config)
        markup = await asyncio.to_thread(extract_content, page, address)
        document = render_document(markup, address)
        wanted = len(plain_text(candidate.text)) * KEPT_LENGTH_RATIO
        if not document.plain or len(document.plain) < wanted:
            return False
        if not matches_summary(document.plain, candidate.summary):
            return False
        with self.session_factory() as session:
            article = session.get(Article, candidate.id)
            if article is None or article.highlights or article.translations:
                return False
            article.html = markup
            article.text = document.text
            session.commit()
        images = inline_images(document)
        if self.image_cache is not None and images:
            await self.image_cache.download_for_article(
                self.session_factory,
                candidate.id,
                images[:MAX_IMAGES_PER_ARTICLE],
                self.config.collection.max_image_bytes,
            )
        return True


async def reprocess_all() -> ReprocessReport:
    store = ConfigStore.from_environment()
    engine = create_database_engine()
    session_factory = create_session_factory(engine)
    image_cache = ImageCache(Path(os.environ.get("TRACKR_MEDIA_DIR", "/media")))
    config = store.current()
    fetcher = SafeFetcher(timeout_seconds=config.collection.timeout_seconds)
    collector = FeedCollector(session_factory, store, fetcher, image_cache)
    report = await Reprocessor(session_factory, config, collector, image_cache).run()
    engine.dispose()
    return report


def main() -> None:
    report = asyncio.run(reprocess_all())
    print(
        f"reprocessed {report.updated} articles, kept {report.kept} as they were, "
        f"skipped {report.protected} with highlights or translations"
    )


if __name__ == "__main__":
    main()
