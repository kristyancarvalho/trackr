from __future__ import annotations

import json
from collections.abc import Callable
from functools import wraps
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.models import TagConfig
from trackr.config.store import ConfigStore
from trackr.db.models import Tag
from trackr.profiles.config import find_profile, replace_profile
from trackr.ranking.scorer import TAG_LOCK


def serialized[**P, R](change: Callable[P, R]) -> Callable[P, R]:
    @wraps(change)
    def locked(*args: P.args, **kwargs: P.kwargs) -> R:
        with TAG_LOCK:
            return change(*args, **kwargs)

    return locked


def upsert_tag(
    session_factory: sessionmaker[Session], profile_id: str, tag_config: TagConfig
) -> None:
    with session_factory() as session:
        tag = session.scalar(
            select(Tag).where(Tag.profile == profile_id, Tag.name == tag_config.name)
        )
        if tag is None:
            tag = Tag(profile=profile_id, name=tag_config.name)
            session.add(tag)
        tag.keywords = json.dumps(tag_config.keywords)
        session.commit()


def list_tags(
    session_factory: sessionmaker[Session], profile_id: str | None = None
) -> list[dict[str, Any]]:
    statement = select(Tag).order_by(Tag.name)
    if profile_id is not None:
        statement = statement.where(Tag.profile == profile_id)
    with session_factory() as session:
        return [
            {
                "id": tag.id,
                "profile": tag.profile,
                "name": tag.name,
                "keywords": json.loads(tag.keywords),
                "article_count": len(tag.article_links),
            }
            for tag in session.scalars(statement)
        ]


def persist_tags(config_store: ConfigStore, profile_id: str, tags: list[TagConfig]) -> None:
    profile = find_profile(config_store.current(), profile_id)
    replace_profile(config_store, profile.model_copy(update={"tags": tags}))


def find_tag(
    session_factory: sessionmaker[Session], profile_id: str, name: str
) -> dict[str, Any]:
    return next(tag for tag in list_tags(session_factory, profile_id) if tag["name"] == name)


@serialized
def create_tag(
    session_factory: sessionmaker[Session],
    config_store: ConfigStore,
    value: dict[str, Any],
    profile_id: str | None = None,
) -> dict[str, Any]:
    tag_config = TagConfig.model_validate(value)
    profile = find_profile(config_store.current(), profile_id)
    tags = [tag for tag in profile.tags if tag.name.casefold() != tag_config.name.casefold()]
    tags.append(tag_config)
    persist_tags(config_store, profile.id, tags)
    upsert_tag(session_factory, profile.id, tag_config)
    return find_tag(session_factory, profile.id, tag_config.name)


@serialized
def update_tag(
    session_factory: sessionmaker[Session],
    config_store: ConfigStore,
    tag_id: int,
    changes: dict[str, Any],
) -> dict[str, Any] | None:
    with session_factory() as session:
        tag = session.get(Tag, tag_id)
        if tag is None:
            return None
        profile_id = tag.profile
        old_name = tag.name
        tag_config = TagConfig.model_validate(
            {
                "name": changes.get("name", tag.name),
                "keywords": changes.get("keywords", json.loads(tag.keywords)),
            }
        )
    profile = find_profile(config_store.current(), profile_id)
    tags = [item for item in profile.tags if item.name != old_name]
    tags.append(tag_config)
    persist_tags(config_store, profile_id, tags)
    with session_factory() as session:
        updated = session.get(Tag, tag_id)
        if updated is None:
            return None
        updated.name = tag_config.name
        updated.keywords = json.dumps(tag_config.keywords)
        session.commit()
    return find_tag(session_factory, profile_id, tag_config.name)


@serialized
def delete_tag(
    session_factory: sessionmaker[Session], config_store: ConfigStore, tag_id: int
) -> bool:
    with session_factory() as session:
        tag = session.get(Tag, tag_id)
        if tag is None:
            return False
        profile_id, name = tag.profile, tag.name
    profile = config_store.current().profile(profile_id)
    if profile is not None:
        persist_tags(config_store, profile_id, [item for item in profile.tags if item.name != name])
    with session_factory() as session:
        tag = session.get(Tag, tag_id)
        if tag is None:
            return False
        session.delete(tag)
        session.commit()
    return True
