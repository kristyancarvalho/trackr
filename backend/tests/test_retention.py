import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from trackr.articles.retention import PurgeService
from trackr.config.models import RetentionConfig
from trackr.db.models import Article, Base, Image, Note, PurgedUrl


class RetentionTests(unittest.TestCase):
    def test_purge_keeps_marked_and_annotated_articles(self) -> None:
        now = datetime(2026, 12, 24, 12, tzinfo=UTC)
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        with tempfile.TemporaryDirectory() as directory:
            media_dir = Path(directory) / "media"
            media_path = media_dir / "1" / "fixture.png"
            media_path.parent.mkdir(parents=True)
            media_path.write_bytes(b"fixture")
            with factory() as session:
                expired = Article(
                    canonical_url="https://example.org/expired",
                    url_hash="1" * 64,
                    title="Expired",
                    collected_at=now - timedelta(days=8),
                )
                saved = Article(
                    canonical_url="https://example.org/saved",
                    url_hash="2" * 64,
                    title="Saved",
                    saved=True,
                    collected_at=now - timedelta(days=8),
                )
                noted = Article(
                    canonical_url="https://example.org/noted",
                    url_hash="3" * 64,
                    title="Noted",
                    collected_at=now - timedelta(days=8),
                )
                image_article = Article(
                    canonical_url="https://example.org/image",
                    url_hash="4" * 64,
                    title="Image",
                    collected_at=now - timedelta(days=8),
                    images=[
                        Image(
                            original_url="https://example.org/image.png",
                            file_path="1/fixture.png",
                            media_type="image/png",
                        )
                    ],
                )
                session.add_all([expired, saved, noted, image_article])
                session.flush()
                session.add(Note(article_id=noted.id, markdown="Keep this note"))
                session.commit()
            service = PurgeService(factory, media_dir)
            report = service.purge_expired(RetentionConfig(), now)
            with factory() as session:
                remaining = set(session.scalars(select(Article.title)).all())
                purged_hashes = set(session.scalars(select(PurgedUrl.url_hash)).all())
            self.assertEqual(report.deleted_articles, 2)
            self.assertEqual(report.deleted_images, 1)
            self.assertFalse(media_path.exists())
            self.assertEqual(remaining, {"Saved", "Noted"})
            self.assertEqual(purged_hashes, {"1" * 64, "4" * 64})
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
