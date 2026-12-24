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


class NotesApiTests(unittest.TestCase):
    def test_highlight_reanchors_and_note_remains_attached(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "trackr.toml"
            config_path.write_text("[ranking]\nmin_score = 0\n", encoding="utf-8")
            config_store.cache_clear()
            test_token = secrets.token_urlsafe(32)
            with patch.dict(
                os.environ,
                {"TRACKR_CONFIG_PATH": str(config_path), "TRACKR_TOKEN": test_token},
            ):
                with TestClient(app) as client:
                    client_app = cast(Any, client.app)
                    text = "First section. Select this exact passage. Last section."
                    with client_app.state.session_factory() as session:
                        article = Article(
                            canonical_url=f"https://notes.example/{Path(directory).name}",
                            url_hash=(Path(directory).name.encode().hex() + "2" * 64)[:64],
                            title="Annotation fixture",
                            text=text,
                        )
                        session.add(article)
                        session.commit()
                        article_id = article.id
                    headers = {"Authorization": f"Bearer {test_token}"}
                    start = text.index("Select this exact passage.")
                    highlight = client.post(
                        f"/articles/{article_id}/highlights",
                        headers=headers,
                        json={
                            "start": start,
                            "end": start + len("Select this exact passage."),
                            "quoted_text": "Select this exact passage.",
                        },
                    )
                    highlight_id = highlight.json()["data"]["id"]
                    note = client.post(
                        f"/articles/{article_id}/notes",
                        headers=headers,
                        json={"markdown": "Remember this point.", "highlight_id": highlight_id},
                    )
                    updated_highlight = client.patch(
                        f"/highlights/{highlight_id}",
                        headers=headers,
                        json={"quoted_text": "A passage removed from the article."},
                    )
                    article_detail = client.get(f"/articles/{article_id}", headers=headers)
                    notes = client.get("/notes", headers=headers)
                    annotated = client.get("/articles?annotated=true&min_score=0", headers=headers)
            config_store.cache_clear()
        self.assertEqual(highlight.status_code, 201)
        self.assertEqual(note.status_code, 201)
        self.assertTrue(updated_highlight.json()["data"]["detached"])
        self.assertEqual(
            article_detail.json()["data"]["notes"][0]["markdown"], "Remember this point."
        )
        self.assertEqual(notes.json()["data"][0]["article_id"], article_id)
        self.assertEqual(annotated.status_code, 200)
        self.assertIn(article_id, [item["id"] for item in annotated.json()["data"]["items"]])


if __name__ == "__main__":
    unittest.main()
