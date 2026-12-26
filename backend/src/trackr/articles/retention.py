from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, defer, sessionmaker

from trackr.config.models import RetentionConfig
from trackr.db.models import AIUsage, Article, PurgedUrl


@dataclass(frozen=True)
class PurgeReport:
    deleted_articles: int
    deleted_hashes: int
    deleted_images: int


class PurgeService:
    def __init__(self, session_factory: sessionmaker[Session], media_directory: Path) -> None:
        self.session_factory = session_factory
        self.media_directory = media_directory.resolve()

    def purge_expired(self, config: RetentionConfig, now: datetime | None = None) -> PurgeReport:
        current_time = now or datetime.now(UTC)
        article_cutoff = current_time - timedelta(days=config.days)
        hash_cutoff = current_time - timedelta(days=config.purged_hash_days)
        files: list[Path] = []
        with self.session_factory() as session:
            expired = session.scalars(
                select(Article)
                .options(defer(Article.html), defer(Article.text), defer(Article.summary))
                .where(Article.collected_at < article_cutoff)
            ).all()
            deleted_articles = 0
            for article in expired:
                if article.saved or article.notes or article.highlights:
                    continue
                for image in article.images:
                    files.append(self._resolve_media_path(image.file_path))
                remember_purged(session, article.url_hash, current_time)
                session.delete(article)
                deleted_articles += 1
            expired_hashes = session.scalars(
                select(PurgedUrl).where(PurgedUrl.purged_at < hash_cutoff)
            ).all()
            for purged_url in expired_hashes:
                session.delete(purged_url)
            deleted_hashes = len(expired_hashes)
            session.execute(
                delete(AIUsage).where(
                    AIUsage.created_at < article_cutoff,
                    AIUsage.article_id.not_in(select(Article.id)),
                )
            )
            session.commit()
        deleted_images = 0
        for file_path in files:
            for variant in file_path.parent.glob(f"{file_path.stem}.*.*"):
                variant.unlink()
            if file_path.is_file():
                file_path.unlink()
                deleted_images += 1
        return PurgeReport(deleted_articles, deleted_hashes, deleted_images)

    def _resolve_media_path(self, stored_path: str) -> Path:
        candidate = (self.media_directory / stored_path).resolve()
        if candidate != self.media_directory and self.media_directory not in candidate.parents:
            raise ValueError("stored media path escaped the media directory")
        return candidate


def remember_purged(session: Session, digest: str, when: datetime) -> None:
    known = session.scalar(select(PurgedUrl).where(PurgedUrl.url_hash == digest))
    if known is None:
        session.add(PurgedUrl(url_hash=digest, purged_at=when))
    else:
        known.purged_at = when
