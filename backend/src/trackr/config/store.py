from __future__ import annotations

import os
import tempfile
import tomllib
from collections.abc import Mapping
from pathlib import Path
from threading import RLock
from typing import Any

import tomli_w
from pydantic import ValidationError

from trackr.config.models import AppConfig, SourceConfig


class ConfigurationError(Exception):
    pass


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._current: AppConfig | None = None
        self._lock = RLock()

    @classmethod
    def from_environment(cls) -> ConfigStore:
        config_path = os.environ.get("TRACKR_CONFIG_PATH", "config/trackr.toml")
        return cls(Path(config_path))

    def current(self) -> AppConfig:
        with self._lock:
            if self._current is not None:
                return self._current
            return self.reload()

    def all_sources(self) -> list[SourceConfig]:
        config = self.current()
        default_path = Path(
            os.environ.get(
                "TRACKR_DEFAULT_SOURCES_PATH", str(self.path.with_name("default-sources.toml"))
            )
        )
        default_sources: list[SourceConfig] = []
        if default_path.is_file():
            try:
                with default_path.open("rb") as catalog_file:
                    catalog_document = tomllib.load(catalog_file)
                default_sources = [
                    SourceConfig.model_validate(item)
                    for item in catalog_document.get("sources", [])
                ]
            except (OSError, tomllib.TOMLDecodeError, ValidationError, ValueError) as error:
                raise ConfigurationError(str(error)) from error
        disabled = {name.casefold() for name in config.disabled_sources}
        sources = [source for source in default_sources if source.name.casefold() not in disabled]
        sources.extend(config.sources)
        names = [source.name.casefold() for source in sources]
        urls = [str(source.url).casefold() for source in sources]
        if len(names) != len(set(names)) or len(urls) != len(set(urls)):
            raise ConfigurationError("configured source names and URLs must be unique")
        return sources

    def reload(self) -> AppConfig:
        with self._lock:
            try:
                with self.path.open("rb") as config_file:
                    document = tomllib.load(config_file)
                config = AppConfig.model_validate(document)
            except (OSError, tomllib.TOMLDecodeError, ValidationError, ValueError) as error:
                raise ConfigurationError(str(error)) from error
            self._current = config
            return config

    def update(self, changes: Mapping[str, Any]) -> AppConfig:
        with self._lock:
            current = self.current().model_dump(mode="json", exclude_none=True)
            self._merge(current, changes)
            try:
                candidate = AppConfig.model_validate(current)
            except ValidationError as error:
                raise ConfigurationError(str(error)) from error
            self._write(candidate)
            self._current = candidate
            return candidate

    def _write(self, config: AppConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        document = config.model_dump(mode="json", exclude_none=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{self.path.name}.", dir=self.path.parent
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as temporary_file:
                temporary_file.write(tomli_w.dumps(document).encode("utf-8"))
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, self.path)
        except OSError as error:
            temporary_path.unlink(missing_ok=True)
            raise ConfigurationError(str(error)) from error

    @classmethod
    def _merge(cls, target: dict[str, Any], changes: Mapping[str, Any]) -> None:
        for key, value in changes.items():
            if key in target and isinstance(target[key], dict) and isinstance(value, Mapping):
                cls._merge(target[key], value)
            else:
                target[key] = value
