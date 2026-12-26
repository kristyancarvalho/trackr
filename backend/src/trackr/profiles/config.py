from __future__ import annotations

from typing import Any

from trackr.config.models import AppConfig, ProfileConfig
from trackr.config.store import ConfigStore, ConfigurationError


class UnknownProfileError(ConfigurationError):
    pass


def find_profile(config: AppConfig, profile_id: str | None) -> ProfileConfig:
    if profile_id is None:
        return config.profiles[0]
    profile = config.profile(profile_id)
    if profile is None:
        raise UnknownProfileError("profile not found")
    return profile


def save_profiles(
    config_store: ConfigStore,
    profiles: list[ProfileConfig],
    changes: dict[str, Any] | None = None,
) -> None:
    value = [profile.model_dump(mode="json") for profile in profiles]
    config_store.update({**(changes or {}), "profiles": value})


def replace_profile(config_store: ConfigStore, updated: ProfileConfig) -> None:
    profiles = [
        updated if profile.id == updated.id else profile
        for profile in config_store.current().profiles
    ]
    save_profiles(config_store, profiles)
