from __future__ import annotations

import logging
import os
import shutil
import tempfile
import tomllib
from collections.abc import Mapping
from pathlib import Path
from threading import RLock
from typing import Any

import tomli_w
from pydantic import ValidationError

from trackr.config.models import AppConfig, SourceConfig, upgrade_document

logger = logging.getLogger("trackr.config")
SHARED_FILE_MODE = 0o664


class ConfigurationError(Exception):
    pass


class ConfigStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._current: AppConfig | None = None
        self._seen: int | None = None
        self._lock = RLock()

    @classmethod
    def from_environment(cls) -> ConfigStore:
        config_path = os.environ.get("TRACKR_CONFIG_PATH", "config/trackr.toml")
        return cls(Path(config_path))

    def current(self) -> AppConfig:
        with self._lock:
            if self._current is None:
                return self.reload()
            modified = self._modified()
            if modified == self._seen:
                return self._current
            try:
                return self.reload()
            except ConfigurationError as error:
                logger.warning("keeping the last valid configuration: %s", error)
                self._seen = modified
                return self._current

    def _modified(self) -> int | None:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def catalog_sources(self) -> list[SourceConfig]:
        default_path = Path(
            os.environ.get(
                "TRACKR_DEFAULT_SOURCES_PATH", str(self.path.with_name("default-sources.toml"))
            )
        )
        if not default_path.is_file():
            return []
        try:
            with default_path.open("rb") as catalog_file:
                catalog_document = tomllib.load(catalog_file)
            return [
                SourceConfig.model_validate(item) for item in catalog_document.get("sources", [])
            ]
        except (OSError, tomllib.TOMLDecodeError, ValidationError, ValueError) as error:
            raise ConfigurationError(str(error)) from error

    def catalog_names(self) -> set[str]:
        return {source.name for source in self.catalog_sources()}

    def all_sources(self) -> list[SourceConfig]:
        config = self.current()
        default_sources = self.catalog_sources()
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
                upgraded = upgrade_document(document)
                config = AppConfig.model_validate(upgraded)
            except (OSError, tomllib.TOMLDecodeError, ValidationError, ValueError) as error:
                raise ConfigurationError(str(error)) from error
            if "profiles" not in document:
                self._persist_upgrade(config)
            self._current = config
            self._seen = self._modified()
            return config

    def _persist_upgrade(self, config: AppConfig) -> None:
        backup = self.path.with_name(f"{self.path.name}.bak")
        try:
            if not backup.exists():
                shutil.copy2(self.path, backup)
            self._write(config)
        except (OSError, ConfigurationError) as error:
            logger.warning("the upgraded configuration was not written: %s", error)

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
            self._seen = self._modified()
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
            temporary_path.chmod(SHARED_FILE_MODE)
            os.replace(temporary_path, self.path)
        except OSError as error:
            temporary_path.unlink(missing_ok=True)
            raise ConfigurationError(str(error)) from error

    @classmethod
    def _merge(cls, target: dict[str, Any], changes: Mapping[str, Any]) -> None:
        for key, value in changes.items():
            if value is None:
                target.pop(key, None)
            elif isinstance(value, Mapping) and isinstance(target.get(key), dict):
                cls._merge(target[key], value)
            else:
                target[key] = value
