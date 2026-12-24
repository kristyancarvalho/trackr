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
from trackr.db.models import Article


class ManagementApiTests(unittest.TestCase):
    def test_sources_and_tags_update_config_and_preserve_saved_articles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "trackr.toml"
            config_path.write_text("[collection]\ninterval_minutes = 30\n", encoding="utf-8")
            config_store.cache_clear()
            test_token = secrets.token_urlsafe(32)
            with patch.dict(
                os.environ,
                {"TRACKR_CONFIG_PATH": str(config_path), "TRACKR_TOKEN": test_token},
            ):
                with TestClient(app) as client:
                    client_app = cast(Any, client.app)
                    headers = {"Authorization": f"Bearer {test_token}"}
                    tag_name = f"kernel-{Path(directory).name}"
                    renamed_tag_name = f"systems-{Path(directory).name}"
                    source_response = client.post(
                        "/sources",
                        headers=headers,
                        json={
                            "name": "Fixture feed",
                            "url": "https://feed.example/rss",
                            "language": "en",
                        },
                    )
                    source_id = source_response.json()["data"]["id"]
                    tag_response = client.post(
                        "/tags",
                        headers=headers,
                        json={"name": tag_name, "keywords": ["linux kernel"]},
                    )
                    tag_id = tag_response.json()["data"]["id"]
                    with client_app.state.session_factory() as session:
                        article = Article(
                            source_id=source_id,
                            canonical_url=f"https://feed.example/{Path(directory).name}",
                            url_hash=(Path(directory).name.encode().hex() + "1" * 64)[:64],
                            title="Saved story",
                            saved=True,
                        )
                        session.add(article)
                        session.commit()
                        article_id = article.id
                    renamed_tag = client.patch(
                        f"/tags/{tag_id}",
                        headers=headers,
                        json={"name": renamed_tag_name, "keywords": ["kernel"]},
                    )
                    disabled_source = client.patch(
                        f"/sources/{source_id}", headers=headers, json={"enabled": False}
                    )
                    deleted_source = client.delete(f"/sources/{source_id}", headers=headers)
                    article_detail = client.get(f"/articles/{article_id}", headers=headers)
                    deleted_tag = client.delete(f"/tags/{tag_id}", headers=headers)
            config_store.cache_clear()
        self.assertEqual(source_response.status_code, 201)
        self.assertEqual(tag_response.status_code, 201)
        self.assertEqual(renamed_tag.status_code, 200)
        self.assertEqual(renamed_tag.json()["data"]["name"], renamed_tag_name)
        self.assertFalse(disabled_source.json()["data"]["enabled"])
        self.assertEqual(deleted_source.status_code, 200)
        self.assertEqual(article_detail.status_code, 200)
        self.assertTrue(article_detail.json()["data"]["saved"])
        self.assertIsNone(article_detail.json()["data"]["source"])
        self.assertEqual(deleted_tag.status_code, 200)


if __name__ == "__main__":
    unittest.main()
