from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.models import TagConfig
from trackr.config.store import ConfigStore
from trackr.db.models import Tag


def upsert_tag(session_factory: sessionmaker[Session], tag_config: TagConfig) -> Tag:
    with session_factory() as session:
        tag = session.scalar(select(Tag).where(Tag.name == tag_config.name))
        if tag is None:
            tag = Tag(name=tag_config.name, keywords=json.dumps(tag_config.keywords))
            session.add(tag)
        else:
            tag.keywords = json.dumps(tag_config.keywords)
        session.commit()
        session.refresh(tag)
        return tag


def list_tags(session_factory: sessionmaker[Session]) -> list[dict[str, Any]]:
    with session_factory() as session:
        tags = session.scalars(select(Tag).order_by(Tag.name)).all()
        return [
            {
                "id": tag.id,
                "name": tag.name,
                "keywords": json.loads(tag.keywords),
                "article_count": len(tag.article_links),
            }
            for tag in tags
        ]


def persist_tags(config_store: ConfigStore, tags: list[TagConfig]) -> None:
    config_store.update({"tags": [tag.model_dump(mode="json") for tag in tags]})


def create_tag(
    session_factory: sessionmaker[Session], config_store: ConfigStore, value: dict[str, Any]
) -> dict[str, Any]:
    tag_config = TagConfig.model_validate(value)
    tags = [
        tag
        for tag in config_store.current().tags
        if tag.name.casefold() != tag_config.name.casefold()
    ]
    tags.append(tag_config)
    persist_tags(config_store, tags)
    upsert_tag(session_factory, tag_config)
    return next(tag for tag in list_tags(session_factory) if tag["name"] == tag_config.name)


def update_tag(
    session_factory: sessionmaker[Session],
    config_store: ConfigStore,
    tag_id: int,
    changes: dict[str, Any],
) -> dict[str, Any] | None:
    current_tags = config_store.current().tags
    with session_factory() as session:
        tag = session.get(Tag, tag_id)
        if tag is None:
            return None
        old_name = tag.name
        tag_config = TagConfig.model_validate(
            {
                "name": changes.get("name", tag.name),
                "keywords": changes.get("keywords", json.loads(tag.keywords)),
            }
        )
    tags = [item for item in current_tags if item.name != old_name]
    tags.append(tag_config)
    persist_tags(config_store, tags)
    with session_factory() as session:
        updated = session.get(Tag, tag_id)
        if updated is None:
            return None
        updated.name = tag_config.name
        updated.keywords = json.dumps(tag_config.keywords)
        session.commit()
    return next(
        tag
        for tag in list_tags(session_factory)
        if tag["id"] == tag_id or tag["name"] == tag_config.name
    )


def delete_tag(
    session_factory: sessionmaker[Session], config_store: ConfigStore, tag_id: int
) -> bool:
    with session_factory() as session:
        tag = session.get(Tag, tag_id)
        if tag is None:
            return False
        name = tag.name
    tags = [item for item in config_store.current().tags if item.name != name]
    persist_tags(config_store, tags)
    with session_factory() as session:
        tag = session.get(Tag, tag_id)
        if tag is None:
            return False
        session.delete(tag)
        session.commit()
    return True
