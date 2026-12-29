from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.store import ConfigStore
from trackr.db.models import Base, Tag
from trackr.ranking import scorer
from trackr.tags.service import create_tag, delete_tag, update_tag


class TagChangesDuringRankingTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "trackr.toml"
        path.write_text("", encoding="utf-8")
        self.store = ConfigStore(path)
        engine = create_engine(f"sqlite:///{directory.name}/trackr.sqlite3")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.factory: sessionmaker[Session] = sessionmaker(bind=engine, expire_on_commit=False)

    def rank_while(self, change: object) -> None:
        compare = scorer.repeated_sources

        def changing(*args: object) -> object:
            worker = threading.Thread(target=change)  # type: ignore[arg-type]
            worker.start()
            worker.join(timeout=10)
            return compare(*args)  # type: ignore[arg-type]

        with patch.object(scorer, "repeated_sources", changing):
            scorer.rank_articles(self.factory, self.store.current)

    def names(self) -> list[str]:
        with self.factory() as session:
            return list(session.scalars(select(Tag.name).order_by(Tag.name)))

    def test_deleted_tag_stays_deleted(self) -> None:
        tag = create_tag(self.factory, self.store, {"name": "kernel", "keywords": ["kernel"]})
        self.rank_while(lambda: delete_tag(self.factory, self.store, tag["id"]))
        self.assertEqual(self.names(), [])

    def test_renamed_tag_is_not_duplicated(self) -> None:
        tag = create_tag(self.factory, self.store, {"name": "kernel", "keywords": ["kernel"]})
        self.rank_while(
            lambda: update_tag(self.factory, self.store, tag["id"], {"name": "systems"})
        )
        self.assertEqual(self.names(), ["systems"])
