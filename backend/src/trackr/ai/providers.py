from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import quote

import httpx

from trackr.ai.secrets import KeyStore
from trackr.config.models import AppConfig

KEY_ENVIRONMENTS = {
    "openrouter": "OPENROUTER_API_KEY",
    "huggingface": "HF_TOKEN",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "google": "GEMINI_API_KEY",
}
OPENAI_ENDPOINTS = {
    "openrouter": "https://openrouter.ai/api/v1",
    "huggingface": "https://router.huggingface.co/v1",
    "openai": "https://api.openai.com/v1",
}


EMPTY_COMPLETION_MESSAGE = "The provider returned an empty completion"


MODEL_ENDPOINTS = {
    "anthropic": "https://api.anthropic.com/v1/models?limit=1000",
    "google": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
}


class ProviderError(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def require_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProviderError(EMPTY_COMPLETION_MESSAGE)
    return value.strip()


def strip_fences(value: str) -> str:
    text = value.strip()
    if text.startswith("```") and text.endswith("```"):
        return text[3:-3].removeprefix("json").strip()
    return text


class AIProvider:
    def __init__(
        self,
        name: str,
        model: str,
        api_key: str,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.transport = transport
        self.client: httpx.AsyncClient | None = None
        self.skip_reasoning = name == "openrouter"

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    async def complete(self, system: str, prompt: str) -> str:
        if self.name == "anthropic":
            return await self._anthropic(system, prompt)
        if self.name == "google":
            return await self._google(system, prompt)
        return await self._openai(system, prompt)

    async def _openai(self, system: str, prompt: str) -> str:
        endpoint = self.base_url or OPENAI_ENDPOINTS.get(self.name)
        if endpoint is None:
            raise ProviderError("An OpenAI-compatible provider requires a base_url")
        url = endpoint.rstrip("/")
        if not url.endswith("/chat/completions"):
            url = f"{url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if self.skip_reasoning:
            try:
                response = await self._post(
                    url, {**payload, "reasoning": {"effort": "none"}}, headers
                )
            except ProviderError as error:
                if error.status != 400:
                    raise
                self.skip_reasoning = False
                response = await self._post(url, payload, headers)
        else:
            response = await self._post(url, payload, headers)
        try:
            value = response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ProviderError("The provider returned an invalid chat completion") from error
        return require_text(value)

    async def _anthropic(self, system: str, prompt: str) -> str:
        payload = {
            "model": self.model,
            "max_tokens": 4096,
            "system": system,
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        response = await self._post("https://api.anthropic.com/v1/messages", payload, headers)
        try:
            blocks = response.json()["content"]
            value = "".join(block["text"] for block in blocks if block.get("type") == "text")
        except (KeyError, TypeError, ValueError) as error:
            raise ProviderError("The provider returned an invalid message") from error
        return require_text(value)

    async def _google(self, system: str, prompt: str) -> str:
        model = quote(self.model, safe=".-")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        }
        response = await self._post(url, payload, {"x-goog-api-key": self.api_key})
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
            value = "".join(part["text"] for part in parts)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ProviderError("The provider returned an invalid content response") from error
        return require_text(value)

    async def _post(
        self, url: str, payload: dict[str, Any], headers: dict[str, str]
    ) -> httpx.Response:
        request_headers = {"Content-Type": "application/json", **headers}
        if self.client is None:
            self.client = httpx.AsyncClient(timeout=90, transport=self.transport)
        try:
            response = await self.client.post(url, json=payload, headers=request_headers)
        except httpx.HTTPError as error:
            raise ProviderError("The provider request failed") from error
        if response.is_error:
            raise ProviderError(
                f"The provider returned HTTP {response.status_code}", response.status_code
            )
        return response


def key_environment(config: AppConfig, name: str) -> str | None:
    provider_config = config.providers.get(name)
    return provider_config.api_key_env if provider_config else KEY_ENVIRONMENTS.get(name)


def base_url_for(config: AppConfig, name: str) -> str | None:
    provider_config = config.providers.get(name)
    if provider_config is None or provider_config.base_url is None:
        return None
    return str(provider_config.base_url)


def resolve_key(config: AppConfig, name: str) -> tuple[str, str | None]:
    environment = key_environment(config, name)
    if environment and os.environ.get(environment):
        return os.environ[environment], "environment"
    stored = KeyStore().get(name)
    return (stored, "app") if stored else ("", None)


def is_known_provider(config: AppConfig, name: str) -> bool:
    return name in KEY_ENVIRONMENTS or name in config.providers


def create_provider(
    config: AppConfig, transport: httpx.AsyncBaseTransport | None = None
) -> AIProvider:
    name = config.translation.provider
    model = config.translation.model
    if not name:
        raise ProviderError("Choose an AI provider in configuration")
    if not model:
        raise ProviderError("Choose a model in configuration")
    api_key, source = resolve_key(config, name)
    if source is None:
        environment = key_environment(config, name)
        hint = f" or set {environment}" if environment else ""
        raise ProviderError(f"Add an API key for {name} in Preferences{hint}")
    return AIProvider(name, model, api_key, base_url_for(config, name), transport)


async def list_models(
    config: AppConfig, name: str, transport: httpx.AsyncBaseTransport | None = None
) -> list[str]:
    api_key, source = resolve_key(config, name)
    if source is None and name != "openrouter":
        raise ProviderError("Add an API key before listing models")
    url = MODEL_ENDPOINTS.get(name)
    if url is None:
        endpoint = base_url_for(config, name) or OPENAI_ENDPOINTS.get(name)
        if endpoint is None:
            raise ProviderError("An OpenAI-compatible provider requires a base_url")
        url = endpoint.rstrip("/").removesuffix("/chat/completions") + "/models"
    headers: dict[str, str] = {}
    if name == "anthropic":
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    elif name == "google":
        headers = {"x-goog-api-key": api_key}
    elif api_key:
        headers = {"Authorization": f"Bearer {api_key}"}
    try:
        async with httpx.AsyncClient(timeout=30, transport=transport) as client:
            response = await client.get(url, headers=headers)
        if response.is_error:
            raise ProviderError(f"The provider returned HTTP {response.status_code}")
        payload = response.json()
        items = payload["models" if name == "google" else "data"]
        names = [str(item["name" if name == "google" else "id"]) for item in items]
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
        raise ProviderError("The provider did not return a model list") from error
    return sorted(value.removeprefix("models/") for value in names)


def provider_status(config: AppConfig) -> list[dict[str, object]]:
    names = list(dict.fromkeys([*KEY_ENVIRONMENTS, *config.providers]))
    result = []
    for name in names:
        source = resolve_key(config, name)[1]
        result.append(
            {
                "name": name,
                "configured": is_known_provider(config, name),
                "key_present": source is not None,
                "key_source": source,
                "api_key_env": key_environment(config, name),
                "base_url": base_url_for(config, name),
            }
        )
    return result


def parse_score(value: str) -> int:
    try:
        parsed = json.loads(strip_fences(value))
        score = int(parsed["score"] if isinstance(parsed, dict) else parsed)
    except (KeyError, TypeError, ValueError) as error:
        raise ProviderError("The provider returned an invalid score") from error
    if not 0 <= score <= 100:
        raise ProviderError("The provider returned a score outside 0 to 100")
    return score
