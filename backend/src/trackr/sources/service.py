from __future__ import annotations

import builtins
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trackr.articles.retention import remember_purged
from trackr.config.models import SourceConfig
from trackr.config.store import ConfigStore, ConfigurationError
from trackr.db.models import Article, ProfileSource, Source
from trackr.feeds.collector import seed_sources
from trackr.media.cache import ImageCache
from trackr.profiles.config import find_profile, save_profiles
from trackr.profiles.membership import belongs, with_source, without_source


class SourceService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        config_store: ConfigStore,
        image_cache: ImageCache,
    ) -> None:
        self.session_factory = session_factory
        self.config_store = config_store
        self.image_cache = image_cache

    def list(self, profile_id: str | None = None) -> builtins.list[dict[str, Any]]:
        with self.session_factory() as session:
            followed: dict[int, list[str]] = {}
            for row in session.scalars(select(ProfileSource).order_by(ProfileSource.profile)):
                followed.setdefault(row.source_id, []).append(row.profile)
            sources = session.scalars(select(Source).order_by(Source.name)).all()
            return [
                self._serialize(source, followed.get(source.id, []))
                for source in sources
                if profile_id is None or profile_id in followed.get(source.id, [])
            ]

    def create(self, value: dict[str, Any]) -> dict[str, Any]:
        value = dict(value)
        profile = find_profile(self.config_store.current(), value.pop("profile", None))
        source_config = SourceConfig.model_validate(value)
        for existing in self.config_store.all_sources():
            if existing.name.casefold() == source_config.name.casefold() or str(
                existing.url
            ) == str(source_config.url):
                raise ConfigurationError("source name and URL must be unique")
        configured = self.config_store.current().sources
        next_sources = [item.model_dump(mode="json") for item in configured]
        next_sources.append(source_config.model_dump(mode="json"))
        member = with_source(profile, source_config.name, self.config_store.catalog_names())
        save_profiles(
            self.config_store,
            [
                member if item.id == member.id else item
                for item in self.config_store.current().profiles
            ],
            {"sources": next_sources},
        )
        seed_sources(self.session_factory, self.config_store)
        with self.session_factory() as session:
            source = session.scalar(select(Source).where(Source.url == str(source_config.url)))
            if source is None:
                raise ConfigurationError("source was not stored")
            return self._serialize(source, [profile.id])

    def update(self, source_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
        with self.session_factory() as session:
            source = session.get(Source, source_id)
            if source is None:
                return None
            source_config = SourceConfig.model_validate(
                {
                    "name": changes.get("name", source.name),
                    "url": changes.get("url", source.url),
                    "language": changes.get("language", source.language),
                    "category": changes.get("category", source.category),
                    "weight": changes.get("weight", source.weight),
                    "enabled": changes.get("enabled", source.enabled),
                }
            )
            old_name = source.name
            old_url = source.url
        current = self.config_store.current()
        custom_sources = [
            item for item in current.sources if str(item.url) == old_url or item.name == old_name
        ]
        next_sources = [
            item.model_dump(mode="json")
            for item in current.sources
            if str(item.url) != old_url and item.name != old_name
        ]
        next_sources.append(source_config.model_dump(mode="json"))
        disabled = set(current.disabled_sources)
        if not custom_sources:
            disabled.add(old_name)
        catalog = self.config_store.catalog_names()
        profiles = current.profiles
        if source_config.name != old_name:
            profiles = [
                with_source(without_source(item, old_name, catalog), source_config.name, catalog)
                if belongs(item, old_name, catalog)
                else item
                for item in profiles
            ]
        save_profiles(
            self.config_store,
            profiles,
            {"sources": next_sources, "disabled_sources": sorted(disabled)},
        )
        with self.session_factory() as session:
            source = session.get(Source, source_id)
            if source is None:
                return None
            source.name = source_config.name
            source.url = str(source_config.url)
            source.language = source_config.language
            source.category = source_config.category
            source.weight = source_config.weight
            source.enabled = source_config.enabled
            session.commit()
        seed_sources(self.session_factory, self.config_store)
        return next((item for item in self.list() if item["id"] == source_id), None)

    def delete(self, source_id: int) -> bool:
        current = self.config_store.current()
        with self.session_factory() as session:
            source = session.get(Source, source_id)
            if source is None:
                return False
            source_name = source.name
            source_url = source.url
        remaining = [
            item.model_dump(mode="json")
            for item in current.sources
            if str(item.url) != source_url and item.name != source_name
        ]
        disabled = set(current.disabled_sources)
        if not any(str(item.url) == source_url for item in current.sources):
            disabled.add(source_name)
        profiles = [
            item.model_copy(
                update={
                    "sources": [name for name in item.sources if name != source_name],
                    "without": [name for name in item.without if name != source_name],
                }
            )
            for item in current.profiles
        ]
        save_profiles(
            self.config_store,
            profiles,
            {"sources": remaining, "disabled_sources": sorted(disabled)},
        )
        images: list[Path] = []
        with self.session_factory() as session:
            source = session.get(Source, source_id)
            if source is None:
                return False
            articles = session.scalars(select(Article).where(Article.source_id == source_id)).all()
            for article in articles:
                if article.saved or article.notes or article.highlights:
                    article.source_id = None
                    continue
                for image in article.images:
                    images.append(self.image_cache.resolve(image.file_path))
                remember_purged(session, article.url_hash, datetime.now(UTC))
                session.delete(article)
            session.delete(source)
            session.commit()
        for path in images:
            if path.is_file():
                path.unlink()
        return True

    @staticmethod
    def _serialize(source: Source, profiles: builtins.list[str]) -> dict[str, Any]:
        return {
            "profiles": profiles,
            "id": source.id,
            "name": source.name,
            "url": source.url,
            "language": source.language,
            "category": source.category,
            "weight": source.weight,
            "enabled": source.enabled,
            "last_error": source.last_error,
            "last_collected_at": source.last_collected_at,
        }
