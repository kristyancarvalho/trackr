import os
import secrets
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

import isolation as isolation
from fastapi.testclient import TestClient

from trackr.api.app import app, config_store
from trackr.config.models import AppConfig
from trackr.config.store import ConfigStore, ConfigurationError


class ConfigStoreTests(unittest.TestCase):
    def test_defaults_and_atomic_update_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trackr.toml"
            path.write_text("[collection]\ninterval_minutes = 30\n", encoding="utf-8")
            store = ConfigStore(path)
            updated = store.update({"ranking": {"min_score": 35}})
            self.assertEqual(updated.collection.interval_minutes, 30)
            self.assertEqual(ConfigStore(path).current().ranking.min_score, 35)

    def test_invalid_file_does_not_replace_last_valid_config(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trackr.toml"
            path.write_text("[ranking]\nmin_score = 20\n", encoding="utf-8")
            store = ConfigStore(path)
            self.assertEqual(store.current().ranking.min_score, 20)
            path.write_text("[ranking]\nmin_score = 101\n", encoding="utf-8")
            with self.assertRaises(ConfigurationError):
                store.reload()
            self.assertEqual(store.current().ranking.min_score, 20)

    def test_duplicate_names_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            tags = [{"name": "Linux"}, {"name": "linux"}]
            AppConfig.model_validate({"profiles": [{"id": "a", "name": "A", "tags": tags}]})

    def test_resource_limits_cannot_exceed_product_limits(self) -> None:
        invalid_values = [
            {"collection": {"timeout_seconds": 21}},
            {"collection": {"max_response_bytes": 5_000_001}},
            {"collection": {"max_image_bytes": 10_000_001}},
            {"collection": {"first_collection_days": 8}},
            {"retention": {"purged_hash_days": 91}},
            {"ranking": {"max_ai_articles_day": 101}},
        ]
        for values in invalid_values:
            with self.subTest(values=values), self.assertRaises(ValueError):
                AppConfig.model_validate(values)

    def test_config_routes_require_token_and_patch_values(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trackr.toml"
            path.write_text("[ranking]\nmin_score = 20\n", encoding="utf-8")
            config_store.cache_clear()
            test_token = secrets.token_urlsafe(32)
            with patch.dict(
                os.environ, {"TRACKR_CONFIG_PATH": str(path), "TRACKR_TOKEN": test_token}
            ):
                with TestClient(app) as client:
                    unauthorized = client.get("/config")
                    response = client.patch(
                        "/config",
                        headers={"Authorization": f"Bearer {test_token}"},
                        json={
                            "ranking": {"min_score": 45},
                            "collection": {"interval_minutes": 45},
                            "retention": {"days": 10},
                        },
                    )
                    scheduler = cast(Any, client.app).state.scheduler
                    interval_seconds = (
                        scheduler.get_job("collect_sources").trigger.interval.total_seconds()
                    )
            config_store.cache_clear()
        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(unauthorized.json()["error"]["code"], "unauthorized")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["ranking"]["min_score"], 45)
        self.assertEqual(response.json()["data"]["collection"]["interval_minutes"], 45)
        self.assertEqual(interval_seconds, 2700)


if __name__ == "__main__":
    unittest.main()
