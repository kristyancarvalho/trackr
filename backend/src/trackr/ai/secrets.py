from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

SECRETS_FILE = "secrets.json"


class KeyStore:
    def __init__(self, path: Path | None = None) -> None:
        directory = Path(os.environ.get("TRACKR_DATA_DIR", "/data"))
        self.path = path or directory / SECRETS_FILE

    def get(self, provider: str) -> str:
        return self._read().get(provider, "")

    def set(self, provider: str, key: str) -> None:
        self._write({**self._read(), provider: key})

    def delete(self, provider: str) -> None:
        values = self._read()
        if values.pop(provider, None) is not None:
            self._write(values)

    def _read(self) -> dict[str, str]:
        try:
            values = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(values, dict):
            return {}
        return {str(name): str(key) for name, key in values.items()}

    def _write(self, values: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix=".secrets-", dir=self.path.parent)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(values, stream)
        os.replace(temporary, self.path)
