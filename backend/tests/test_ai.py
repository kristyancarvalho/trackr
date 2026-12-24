import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
import isolation as isolation
from fastapi.testclient import TestClient

from trackr.ai.providers import AIProvider
from trackr.ai.service import AIService
from trackr.api.app import app, config_store
from trackr.config.models import AppConfig
from trackr.db.models import AIUsage, Article, Base, Note
from trackr.db.session import create_database_engine, create_session_factory


class AIProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_openai_compatible_request_uses_user_selected_model(self) -> None:
        captured: list[httpx.Request] = []

        async def respond(request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "Translated"}}]},
            )

        provider = AIProvider(
            "openai",
            "fixture/model",
            "secret-token",
            transport=httpx.MockTransport(respond),
        )
        result = await provider.complete("system", "prompt")
        self.assertEqual(result, "Translated")
        self.assertEqual(str(captured[0].url), "https://api.openai.com/v1/chat/completions")
        self.assertEqual(captured[0].headers["authorization"], "Bearer secret-token")
        self.assertEqual(json.loads(captured[0].content)["model"], "fixture/model")

    async def test_google_provider_uses_generate_content_contract(self) -> None:
        captured: list[httpx.Request] = []

        async def respond(request: httpx.Request) -> httpx.Response:
            captured.append(request)
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Translated"}]}}]},
            )

        provider = AIProvider(
            "google", "chosen-model", "secret-token", transport=httpx.MockTransport(respond)
        )
        self.assertEqual(await provider.complete("system", "prompt"), "Translated")
        self.assertTrue(str(captured[0].url).endswith("/models/chosen-model:generateContent"))
        self.assertEqual(captured[0].headers["x-goog-api-key"], "secret-token")


class AIServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.directory.name) / "ai.sqlite3"
        self.engine = create_database_engine(f"sqlite:///{self.database_path}")
        Base.metadata.create_all(self.engine)
        self.session_factory = create_session_factory(self.engine)

    def tearDown(self) -> None:
        self.engine.dispose()
        self.directory.cleanup()

    async def test_translation_caches_result_and_never_sends_notes(self) -> None:
        prompts: list[str] = []

        async def respond(request: httpx.Request) -> httpx.Response:
            payload = json.loads(request.content)
            prompts.append(payload["messages"][1]["content"])
            text = "Título traduzido" if len(prompts) == 1 else '["Parágrafo traduzido"]'
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

        with self.session_factory() as session:
            article = Article(
                canonical_url="https://ai.example/article",
                url_hash="a" * 64,
                title="Article title",
                text="Article paragraph.",
            )
            session.add(article)
            session.flush()
            session.add(Note(article_id=article.id, markdown="Private note must stay local"))
            session.commit()
            article_id = article.id
        config = AppConfig.model_validate(
            {"translation": {"provider": "openai", "model": "fixture/model"}}
        )
        service = AIService(
            self.session_factory,
            config,
            httpx.MockTransport(respond),
        )
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-token"}):
            translation, created = await service.translate(article_id, "pt-BR")
            cached, recreated = await service.translate(article_id, "pt-BR")
        self.assertTrue(created)
        self.assertFalse(recreated)
        self.assertEqual(translation["id"], cached["id"])
        self.assertIn("Parágrafo traduzido", str(translation["html"]))
        self.assertNotIn("Private note must stay local", " ".join(prompts))
        self.assertEqual(len(prompts), 2)

    async def test_translation_retries_only_the_failed_chunk_and_reports_progress(self) -> None:
        paragraphs = ["first " * 300, "second " * 300, "third " * 300]
        attempts: dict[str, int] = {}

        async def respond(request: httpx.Request) -> httpx.Response:
            prompt = json.loads(request.content)["messages"][1]["content"]
            if "Paragraphs: " not in prompt:
                return httpx.Response(200, json={"choices": [{"message": {"content": "T"}}]})
            values = json.loads(prompt.split("Paragraphs: ", 1)[1])
            word = values[0].split()[0]
            attempts[word] = attempts.get(word, 0) + 1
            if word == "second" and attempts[word] == 1:
                return httpx.Response(429)
            text = json.dumps([f"pt {value.split()[0]}" for value in values])
            return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

        with self.session_factory() as session:
            article = Article(
                canonical_url="https://ai.example/long",
                url_hash="b" * 64,
                title="Long",
                text="\n\n".join(paragraphs),
            )
            session.add(article)
            session.commit()
            article_id = article.id
        config = AppConfig.model_validate(
            {"translation": {"provider": "openai", "model": "fixture/model"}}
        )
        service = AIService(self.session_factory, config, httpx.MockTransport(respond))
        progress: list[dict[str, object]] = []
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-token"}):
            with patch("trackr.ai.service.RETRY_DELAYS", (0.0, 0.0)):
                translation, _ = await service.translate(article_id, "pt-BR", progress.append)
        self.assertEqual(translation["text"], "pt first\n\npt second\n\npt third")
        self.assertEqual(attempts, {"first": 1, "second": 2, "third": 1})
        self.assertEqual([event["completed"] for event in progress], [1, 2, 3])
        self.assertEqual(sorted(event["start"] for event in progress), [0, 1, 2])

    async def test_summary_is_cached_and_bounded(self) -> None:
        prompts: list[str] = []

        async def respond(request: httpx.Request) -> httpx.Response:
            prompts.append(json.loads(request.content)["messages"][1]["content"])
            return httpx.Response(200, json={"choices": [{"message": {"content": "• Point"}}]})

        with self.session_factory() as session:
            article = Article(
                canonical_url="https://ai.example/summary",
                url_hash="c" * 64,
                title="Summary",
                text="word " * 10_000,
            )
            session.add(article)
            session.commit()
            article_id = article.id
        config = AppConfig.model_validate(
            {"translation": {"provider": "openai", "model": "fixture/model"}}
        )
        service = AIService(self.session_factory, config, httpx.MockTransport(respond))
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-token"}):
            first, created = await service.summarize(article_id, "pt-BR")
            second, recreated = await service.summarize(article_id, "pt-BR")
        self.assertTrue(created)
        self.assertFalse(recreated)
        self.assertEqual((first["text"], second["id"]), ("• Point", first["id"]))
        self.assertEqual(len(prompts), 1)
        self.assertLess(len(prompts[0]), 20_200)
        self.assertIn("language with code pt-BR", prompts[0][-120:])

    async def test_rerank_obeys_daily_limit(self) -> None:
        calls = 0

        async def respond(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(
                200, json={"choices": [{"message": {"content": '{"score": 87}'}}]}
            )

        with self.session_factory() as session:
            session.add_all(
                [
                    Article(
                        canonical_url=f"https://ai.example/{index}",
                        url_hash=str(index) * 64,
                        title=f"Story {index}",
                    )
                    for index in range(1, 4)
                ]
            )
            session.commit()
        config = AppConfig.model_validate(
            {
                "translation": {"provider": "openai", "model": "fixture/model"},
                "ranking": {"ai_rerank": True, "max_ai_articles_day": 1},
            }
        )
        service = AIService(self.session_factory, config, httpx.MockTransport(respond))
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-token"}):
            report = await service.rerank()
        with self.session_factory() as session:
            count = session.query(AIUsage).filter(AIUsage.operation == "rerank").count()
            scores = [article.score for article in session.query(Article).all()]
        self.assertEqual(report["processed"], 1)
        self.assertEqual(report["remaining_today"], 0)
        self.assertEqual(calls, 1)
        self.assertEqual(count, 1)
        self.assertIn(87, scores)


class AIEndpointTests(unittest.TestCase):
    def test_provider_endpoint_reports_presence_without_returning_key(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "trackr.toml"
            config_path.write_text(
                '[translation]\nprovider = "openai"\nmodel = "fixture/model"\n',
                encoding="utf-8",
            )
            config_store.cache_clear()
            test_token = secrets.token_urlsafe(32)
            api_key = secrets.token_urlsafe(32)
            with patch.dict(
                os.environ,
                {
                    "TRACKR_CONFIG_PATH": str(config_path),
                    "TRACKR_TOKEN": test_token,
                    "OPENAI_API_KEY": api_key,
                },
            ):
                with TestClient(app) as client:
                    response = client.get(
                        "/providers", headers={"Authorization": f"Bearer {test_token}"}
                    )
            config_store.cache_clear()
        self.assertEqual(response.status_code, 200)
        providers = response.json()["data"]
        openai = next(provider for provider in providers if provider["name"] == "openai")
        self.assertTrue(openai["key_present"])
        self.assertEqual(openai["api_key_env"], "OPENAI_API_KEY")
        self.assertNotIn(api_key, response.text)


if __name__ == "__main__":
    unittest.main()
