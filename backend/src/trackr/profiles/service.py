from __future__ import annotations

import builtins
import re
import unicodedata
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.models import ProfileConfig, SourceConfig
from trackr.config.store import ConfigStore, ConfigurationError
from trackr.db.models import Source, Tag
from trackr.feeds.collector import seed_sources
from trackr.profiles.config import find_profile, replace_profile, save_profiles
from trackr.profiles.membership import belongs, with_source, without_source
from trackr.profiles.opml import Feed, parse_opml
from trackr.ranking.scorer import TAG_LOCK

SLUG_LENGTH = 32


class LastProfileError(ConfigurationError):
    pass


def slugify(name: str, taken: set[str]) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name.casefold()).strip("-")[:SLUG_LENGTH]
    base = base.strip("-") or "profile"
    slug = base
    number = 2
    while slug in taken:
        slug = f"{base}-{number}"
        number += 1
    return slug


class ProfileService:
    def __init__(
        self, session_factory: sessionmaker[Session], config_store: ConfigStore
    ) -> None:
        self.session_factory = session_factory
        self.config_store = config_store

    def list(self) -> builtins.list[dict[str, Any]]:
        catalog = self.config_store.catalog_names()
        names = [source.name for source in self.config_store.all_sources()]
        return [
            self._serialize(profile, names, catalog)
            for profile in self.config_store.current().profiles
        ]

    def create(self, name: str) -> dict[str, Any]:
        profiles = self.config_store.current().profiles
        identifier = slugify(name, {profile.id for profile in profiles})
        save_profiles(
            self.config_store,
            [*profiles, ProfileConfig(id=identifier, name=name.strip())],
        )
        return self._find(identifier)

    def rename(self, profile_id: str, name: str) -> dict[str, Any]:
        profile = find_profile(self.config_store.current(), profile_id)
        replace_profile(self.config_store, profile.model_copy(update={"name": name.strip()}))
        return self._find(profile_id)

    def delete(self, profile_id: str) -> None:
        config = self.config_store.current()
        find_profile(config, profile_id)
        remaining = [profile for profile in config.profiles if profile.id != profile_id]
        if not remaining:
            raise LastProfileError("the last profile cannot be deleted")
        with TAG_LOCK:
            save_profiles(self.config_store, remaining)
            with self.session_factory() as session:
                session.execute(delete(Tag).where(Tag.profile == profile_id))
                session.commit()
        seed_sources(self.session_factory, self.config_store)

    def set_source(self, profile_id: str, source_id: int, member: bool) -> bool:
        with self.session_factory() as session:
            source = session.get(Source, source_id)
            if source is None:
                return False
            name = source.name
        profile = find_profile(self.config_store.current(), profile_id)
        change = with_source if member else without_source
        replace_profile(
            self.config_store, change(profile, name, self.config_store.catalog_names())
        )
        seed_sources(self.session_factory, self.config_store)
        return True

    def import_opml(self, profile_id: str, content: str) -> dict[str, int]:
        profile = find_profile(self.config_store.current(), profile_id)
        catalog = self.config_store.catalog_names()
        known = {str(source.url).casefold(): source.name for source in self._sources()}
        names = {source.name.casefold() for source in self._sources()}
        custom = list(self.config_store.current().sources)
        counts = {"added": 0, "reused": 0, "skipped": 0}
        for feed in parse_opml(content):
            existing = known.get(feed.url.casefold())
            if existing is None:
                source = self._new_source(feed, names)
                if source is None or str(source.url).casefold() in known:
                    counts["skipped"] += 1
                    continue
                custom.append(source)
                existing = source.name
                known[feed.url.casefold()] = existing
                known[str(source.url).casefold()] = existing
                names.add(existing.casefold())
                counts["added"] += 1
            else:
                counts["reused"] += 1
            profile = with_source(profile, existing, catalog)
        profiles = [
            profile if item.id == profile.id else item
            for item in self.config_store.current().profiles
        ]
        save_profiles(
            self.config_store,
            profiles,
            {"sources": [source.model_dump(mode="json") for source in custom]},
        )
        seed_sources(self.session_factory, self.config_store)
        return counts

    def _sources(self) -> builtins.list[SourceConfig]:
        return self.config_store.all_sources()

    @staticmethod
    def _new_source(feed: Feed, taken: set[str]) -> SourceConfig | None:
        name = feed.name
        number = 2
        while name.casefold() in taken:
            suffix = f" ({number})"
            name = f"{feed.name[: 120 - len(suffix)]}{suffix}"
            number += 1
        try:
            return SourceConfig.model_validate(
                {
                    "name": name,
                    "url": feed.url,
                    "language": feed.language,
                    "category": feed.category,
                }
            )
        except ValidationError:
            return None

    def _find(self, profile_id: str) -> dict[str, Any]:
        return next(profile for profile in self.list() if profile["id"] == profile_id)

    @staticmethod
    def _serialize(
        profile: ProfileConfig, names: builtins.list[str], catalog: set[str]
    ) -> dict[str, Any]:
        return {
            "id": profile.id,
            "name": profile.name,
            "source_count": sum(belongs(profile, name, catalog) for name in names),
            "tag_count": len(profile.tags),
        }
