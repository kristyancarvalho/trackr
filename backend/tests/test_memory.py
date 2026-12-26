from __future__ import annotations

import asyncio
import unittest
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from trackr.config.models import AppConfig, ProfileConfig, TagConfig
from trackr.db.models import Article, Base, ProfileSource, Source
from trackr.feeds.collector import ACTIVE_SOURCES, FeedCollector
from trackr.ranking import scorer


def ranked(batch_size: int) -> list[tuple[int, int, list[str]]]:
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory: sessionmaker[Session] = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        sources = [
            Source(name=f"Source {number}", url=f"https://{number}.example/feed", weight=0.5)
            for number in range(3)
        ]
        session.add_all(sources)
        session.flush()
        session.add_all(
            ProfileSource(profile="technology", source_id=source.id) for source in sources
        )
        session.add_all(
            Article(
                source_id=sources[number % 3].id,
                canonical_url=f"https://example.org/{number}",
                url_hash=f"{number:064d}",
                title="Linux kernel receives a major security update",
                language="en",
                text="A kernel fix." if number % 2 else "A desktop release.",
                published_at=now,
                collected_at=now,
            )
            for number in range(7)
        )
        session.commit()
    tags = [TagConfig(name="kernel", keywords=["kernel fix"])]
    config = AppConfig(profiles=[ProfileConfig(id="technology", name="Technology", tags=tags)])
    with patch.object(scorer, "BATCH_SIZE", batch_size):
        scorer.rank_articles(factory, config, now)
        scorer.rank_articles(factory, config, now)
    with factory() as session:
        return [
            (article.id, article.score, [link.tag.name for link in article.tag_links])
            for article in session.scalars(select(Article).order_by(Article.id))
        ]


class RankingBatchTests(unittest.TestCase):
    def test_small_batches_rank_like_a_single_one(self) -> None:
        single = ranked(1000)
        self.assertEqual(ranked(2), single)
        self.assertEqual(sum(bool(names) for _, _, names in single), 3)


class CollectorLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_a_few_sources_are_processed_at_once(self) -> None:
        collector = FeedCollector.__new__(FeedCollector)
        collector._active_sources = asyncio.Semaphore(ACTIVE_SOURCES)
        active = 0
        highest = 0

        async def process(*arguments: object) -> tuple[str, None, int, bool]:
            nonlocal active, highest
            active += 1
            highest = max(highest, active)
            await asyncio.sleep(0.01)
            active -= 1
            return "source", None, 0, False

        with patch.object(collector, "_collect_source", process):
            snapshot: Any = None
            turns = (collector._collect_in_turn(snapshot, AppConfig()) for _ in range(20))
            await asyncio.gather(*turns)
        self.assertEqual(highest, ACTIVE_SOURCES)
