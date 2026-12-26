from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from trackr.config.models import AppConfig, ProfileConfig
from trackr.db.models import Article, ProfileSource, Source


def belongs(profile: ProfileConfig, name: str, catalog: set[str]) -> bool:
    if name in profile.sources:
        return True
    return profile.catalog and name in catalog and name not in profile.without


def with_source(profile: ProfileConfig, name: str, catalog: set[str]) -> ProfileConfig:
    without = [item for item in profile.without if item != name]
    updated = profile.model_copy(update={"without": without})
    if belongs(updated, name, catalog):
        return updated
    return updated.model_copy(update={"sources": [*updated.sources, name]})


def without_source(profile: ProfileConfig, name: str, catalog: set[str]) -> ProfileConfig:
    sources = [item for item in profile.sources if item != name]
    updated = profile.model_copy(update={"sources": sources})
    if not belongs(updated, name, catalog):
        return updated
    return updated.model_copy(update={"without": [*updated.without, name]})


def sync_membership(session: Session, config: AppConfig, catalog: set[str]) -> None:
    sources = session.scalars(select(Source)).all()
    stored = {(row.profile, row.source_id): row for row in session.scalars(select(ProfileSource))}
    previously_followed = {source_id for _, source_id in stored}
    wanted = {
        (profile.id, source.id)
        for profile in config.profiles
        for source in sources
        if belongs(profile, source.name, catalog)
    }
    for key, row in stored.items():
        if key not in wanted:
            session.delete(row)
    for profile_id, source_id in wanted - stored.keys():
        session.add(ProfileSource(profile=profile_id, source_id=source_id))
    followed = {source_id for _, source_id in wanted}
    stale_before = datetime.now(UTC) - timedelta(days=config.retention.days)
    for source in sources:
        if source.id in followed - previously_followed:
            forget_stale_state(source, stale_before)


def forget_stale_state(source: Source, stale_before: datetime) -> None:
    collected = source.last_collected_at
    if collected is None:
        return
    if collected.tzinfo is None:
        collected = collected.replace(tzinfo=UTC)
    if collected < stale_before:
        source.last_collected_at = None
        source.etag = None
        source.last_modified = None


def profile_condition(profile: str, keeps_orphans: bool) -> ColumnElement[bool]:
    member = Article.source_id.in_(
        select(ProfileSource.source_id).where(ProfileSource.profile == profile)
    )
    if not keeps_orphans:
        return member
    return or_(
        member,
        Article.source_id.is_(None),
        Article.source_id.not_in(select(ProfileSource.source_id)),
    )
