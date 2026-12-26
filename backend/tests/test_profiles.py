import os
import secrets
import tempfile
import tomllib
import unittest
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

import isolation as isolation
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from trackr.api.app import app, config_store
from trackr.config.models import upgrade_document
from trackr.config.store import ConfigStore
from trackr.db.models import Article
from trackr.profiles.opml import OpmlError, parse_opml

BACKEND = Path(__file__).resolve().parents[1]
ALEMBIC = os.environ.get("TRACKR_ALEMBIC_CONFIG", str(BACKEND / "alembic.ini"))

LEGACY_CONFIG = """
[ui]
hidden_sidebar = ["favorites", "history"]

[[tags]]
name = "kernel"
keywords = ["linux kernel"]

[[sources]]
name = "Mine"
url = "https://mine.example/feed"
"""

LEGACY_SCHEMA = (
    "DROP TABLE profile_sources",
    "DROP INDEX ix_articles_flags",
    "ALTER TABLE articles ADD COLUMN favorite BOOLEAN NOT NULL DEFAULT 0",
    "CREATE INDEX ix_articles_flags ON articles (read, saved, favorite)",
    "DROP TABLE tags",
    "CREATE TABLE tags (id INTEGER NOT NULL PRIMARY KEY, name VARCHAR(80) NOT NULL UNIQUE, "
    "keywords TEXT NOT NULL, created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)",
    "UPDATE alembic_version SET version_num = '0004_summaries'",
)

LEGACY_ROWS = (
    "INSERT INTO tags (id, name, keywords) VALUES (1, 'kernel', '[]')",
    "INSERT INTO articles (id, canonical_url, url_hash, title, language, summary, html, text, "
    "score, read, saved, favorite) VALUES (1, 'https://a.example/1', 'h1', 'Liked story', 'en', "
    "'', '', 'searchable words', 10, 0, 0, 1)",
    "INSERT INTO article_tags (article_id, tag_id) VALUES (1, 1)",
    "INSERT INTO highlights (article_id, start, \"end\", quoted_text, context, color, detached) "
    "VALUES (1, 0, 10, 'searchable', '', 'gray', 0)",
    "INSERT INTO notes (article_id, markdown) VALUES (1, 'keep me')",
)


class MigrationTests(unittest.TestCase):
    def test_favorites_become_saved_and_nothing_else_is_lost(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            url = f"sqlite:///{Path(directory) / 'legacy.sqlite3'}"
            with patch.dict(os.environ, {"TRACKR_DATABASE_URL": url}):
                alembic = Config(ALEMBIC)
                command.upgrade(alembic, "head")
                engine = create_engine(url)
                with engine.begin() as connection:
                    for statement in LEGACY_SCHEMA + LEGACY_ROWS:
                        connection.execute(text(statement))
                command.upgrade(alembic, "head")
                with engine.connect() as connection:
                    saved: int = connection.execute(text("SELECT saved FROM articles")).scalar_one()
                    columns = [
                        row[1] for row in connection.execute(text("PRAGMA table_info(articles)"))
                    ]
                    counts: dict[str, int] = {
                        table: connection.execute(
                            text(f"SELECT COUNT(*) FROM {table}")
                        ).scalar_one()
                        for table in ("notes", "highlights", "article_tags")
                    }
                    profile: str = connection.execute(text("SELECT profile FROM tags")).scalar_one()
                    found = connection.execute(
                        text("SELECT rowid FROM article_fts WHERE article_fts MATCH 'searchable'")
                    ).all()
                with engine.begin() as connection:
                    connection.execute(text("UPDATE articles SET title = 'Renamed story'"))
                    renamed = connection.execute(
                        text("SELECT rowid FROM article_fts WHERE article_fts MATCH 'Renamed'")
                    ).all()
                engine.dispose()
        self.assertEqual(saved, 1)
        self.assertNotIn("favorite", columns)
        self.assertEqual(counts, {"notes": 1, "highlights": 1, "article_tags": 1})
        self.assertEqual(profile, "linux")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(renamed), 1)


class ConfigUpgradeTests(unittest.TestCase):
    def test_old_configuration_becomes_the_default_profile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trackr.toml"
            path.write_text(LEGACY_CONFIG, encoding="utf-8")
            config = ConfigStore(path).current()
            written = tomllib.loads(path.read_text(encoding="utf-8"))
            backup = path.with_name("trackr.toml.bak").read_text(encoding="utf-8")
        profile = config.profiles[0]
        identity = (profile.id, profile.name, profile.catalog)
        self.assertEqual(identity, ("technology", "Technology", True))
        self.assertEqual(profile.sources, ["Mine"])
        self.assertEqual([tag.name for tag in profile.tags], ["kernel"])
        self.assertEqual(config.ui.hidden_sidebar, ["history"])
        self.assertIn("profiles", written)
        self.assertNotIn("tags", written)
        self.assertEqual(backup, LEGACY_CONFIG)


    def test_only_the_former_default_profile_is_renamed(self) -> None:
        document = {
            "profiles": [
                {"id": "linux", "name": "Linux", "catalog": True},
                {"id": "mine", "name": "Linux", "catalog": False},
            ]
        }
        upgraded = upgrade_document(document)
        self.assertEqual(
            [(item["id"], item["name"]) for item in upgraded["profiles"]],
            [("technology", "Technology"), ("mine", "Linux")],
        )
        own = {"profiles": [{"id": "linux", "name": "Linux", "catalog": False}]}
        self.assertEqual(upgrade_document(own), own)


class OpmlTests(unittest.TestCase):
    def test_nested_feeds_are_read_once(self) -> None:
        feeds = parse_opml(
            '<?xml version="1.0" encoding="UTF-8"?><opml version="2.0"><body>'
            '<outline text="Science"><outline text="Space" xmlUrl="https://space.example/rss"/>'
            '<outline text="Again" xmlUrl="https://space.example/rss"/>'
            '<outline text="Local" xmlUrl="file:///etc/passwd"/></outline></body></opml>'
        )
        self.assertEqual(
            [(feed.name, feed.category) for feed in feeds], [("Space", "Science")]
        )

    def test_declarations_and_other_documents_are_rejected(self) -> None:
        for content in (
            '<!DOCTYPE opml [<!ENTITY a "aaaa">]><opml><body/></opml>',
            "<html><body/></html>",
            "not xml",
        ):
            with self.subTest(content=content), self.assertRaises(OpmlError):
                parse_opml(content)


class ProfileApiTests(unittest.TestCase):
    def test_profiles_separate_articles_and_keep_saved_ones(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trackr.toml"
            path.write_text("", encoding="utf-8")
            catalog = Path(directory) / "catalog.toml"
            catalog.write_text(
                '[[sources]]\nname = "Catalog feed"\nurl = "https://catalog.example/rss"\n',
                encoding="utf-8",
            )
            config_store.cache_clear()
            token = secrets.token_urlsafe(32)
            headers = {"Authorization": f"Bearer {token}"}
            with patch.dict(
                os.environ,
                {
                    "TRACKR_CONFIG_PATH": str(path),
                    "TRACKR_DEFAULT_SOURCES_PATH": str(catalog),
                    "TRACKR_DATABASE_URL": f"sqlite:///{Path(directory) / 'api.sqlite3'}",
                    "TRACKR_TOKEN": token,
                },
            ), TestClient(app) as client:
                self.exercise(cast(Any, client), headers)
            config_store.cache_clear()

    def exercise(self, client: Any, headers: dict[str, str]) -> None:
        def call(method: str, url: str, status: int = 200, **kwargs: Any) -> Any:
            response = client.request(method, url, headers=headers, **kwargs)
            self.assertEqual(response.status_code, status, response.text)
            return response.json().get("data")

        def titles(query: str) -> list[str]:
            return sorted(item["title"] for item in call("GET", f"/articles?{query}")["items"])

        call("DELETE", "/profiles/technology", 409)
        games = call("POST", "/profiles", 201, json={"name": "Jogos Indie"})
        self.assertEqual((games["id"], games["source_count"]), ("jogos-indie", 0))
        call("POST", "/profiles", 422, json={"name": "technology"})
        unknown = {"name": "x", "url": "https://x.example", "profile": "n"}
        call("POST", "/sources", 404, json=unknown)
        imported = call(
            "POST",
            "/profiles/jogos-indie/opml",
            json={
                "content": '<opml><body><outline text="Games" xmlUrl="https://games.example/rss"/>'
                '<outline text="Shared" xmlUrl="https://catalog.example/rss"/></body></opml>'
            },
        )
        self.assertEqual(imported, {"added": 1, "reused": 1, "skipped": 0})
        sources = {item["name"]: item for item in call("GET", "/sources")}
        self.assertEqual(sources["Games"]["profiles"], ["jogos-indie"])
        self.assertEqual(sources["Catalog feed"]["profiles"], ["jogos-indie", "technology"])
        with client.app.state.session_factory() as session:
            for index, name in enumerate(("Games", "Catalog feed")):
                session.add(
                    Article(
                        source_id=sources[name]["id"],
                        canonical_url=f"https://story.example/{index}",
                        url_hash=str(index) * 64,
                        title=f"From {name}",
                        text="A roguelike release",
                        score=50,
                        collected_at=datetime.now(UTC),
                    )
                )
            session.commit()
        call(
            "POST",
            "/tags",
            201,
            json={"name": "rogue", "keywords": ["roguelike"], "profile": "jogos-indie"},
        )
        self.assertEqual(call("GET", "/tags?profile=technology"), [])
        self.assertEqual(titles("profile=technology"), ["From Catalog feed"])
        self.assertEqual(titles("profile=jogos-indie"), ["From Catalog feed", "From Games"])
        self.assertEqual(len(titles("profile=jogos-indie&tag=rogue")), 2)
        games_id = sources["Games"]["id"]
        for item in call("GET", "/articles?profile=jogos-indie")["items"]:
            call("PATCH", f"/articles/{item['id']}", json={"saved": True})
        self.assertEqual(titles("profile=technology&saved=true"), ["From Catalog feed"])
        call("PUT", f"/profiles/technology/sources/{games_id}")
        self.assertEqual(len(titles("profile=technology")), 2)
        call("DELETE", f"/profiles/technology/sources/{games_id}")
        self.assertEqual(titles("profile=technology"), ["From Catalog feed"])
        call("DELETE", "/profiles/jogos-indie")
        saved = titles("profile=technology&saved=true")
        self.assertEqual(saved, ["From Catalog feed", "From Games"])
        self.assertEqual(titles("profile=technology"), ["From Catalog feed"])
        self.assertEqual(call("GET", "/tags"), [])
        call("POST", "/profiles", 201, json={"name": "Other"})
        call("DELETE", "/profiles/technology")
        self.assertEqual([item["id"] for item in call("GET", "/profiles")], ["other"])
        call("PATCH", "/profiles/other", json={"name": "Renamed"})
        call("PATCH", "/profiles/missing", 404, json={"name": "y"})


if __name__ == "__main__":
    unittest.main()
