import os
import secrets
import tempfile
import unittest
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

import isolation as isolation
from fastapi.testclient import TestClient

from trackr.api.app import app, config_store, health
from trackr.db.models import Article


class HealthTests(unittest.TestCase):
    def test_health_returns_data_envelope(self) -> None:
        self.assertEqual(health(), {"data": {"status": "ok"}})

    def test_health_route_does_not_require_a_token(self) -> None:
        with TestClient(app) as client:
            response = client.get("/health")
            schema = client.get("/openapi.json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"data": {"status": "ok"}})
        self.assertEqual(schema.status_code, 404)

    def test_article_routes_filter_search_and_update_marks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "trackr.toml"
            config_path.write_text("[ranking]\nmin_score = 20\n", encoding="utf-8")
            config_store.cache_clear()
            test_token = secrets.token_urlsafe(32)
            with patch.dict(
                os.environ,
                {"TRACKR_CONFIG_PATH": str(config_path), "TRACKR_TOKEN": test_token},
            ):
                with TestClient(app) as client:
                    client_app = cast(Any, client.app)
                    with client_app.state.session_factory() as session:
                        story_slug = Path(directory).name
                        article = Article(
                            canonical_url=f"https://article.example/{story_slug}",
                            url_hash=(story_slug.encode().hex() + "0" * 64)[:64],
                            title="Linux API update",
                            summary="A fixture article for search.",
                            text="The Linux API changed for this fixture.",
                            score=42,
                        )
                        session.add(article)
                        session.commit()
                        article_id = article.id
                    headers = {"Authorization": f"Bearer {test_token}"}
                    search = client.get("/articles?q=linux&min_score=0", headers=headers)
                    update = client.patch(
                        f"/articles/{article_id}", headers=headers, json={"saved": True}
                    )
                    detail = client.get(f"/articles/{article_id}", headers=headers)
            config_store.cache_clear()
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.json()["data"]["items"][0]["title"], "Linux API update")
        self.assertEqual(update.status_code, 200)
        self.assertTrue(detail.json()["data"]["saved"])


if __name__ == "__main__":
    unittest.main()
