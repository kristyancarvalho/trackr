from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import quote

import httpx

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


class ProviderError(Exception):
    pass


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
        response = await self._post(url, payload, {"Authorization": f"Bearer {self.api_key}"})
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
        try:
            async with httpx.AsyncClient(timeout=90, transport=self.transport) as client:
                response = await client.post(url, json=payload, headers=request_headers)
        except httpx.HTTPError as error:
            raise ProviderError("The provider request failed") from error
        if response.is_error:
            raise ProviderError(f"The provider returned HTTP {response.status_code}")
        return response


def create_provider(
    config: AppConfig, transport: httpx.AsyncBaseTransport | None = None
) -> AIProvider:
    name = config.translation.provider
    model = config.translation.model
    if not name:
        raise ProviderError("Choose an AI provider in configuration")
    if not model:
        raise ProviderError("Choose a model in configuration")
    provider_config = config.providers.get(name)
    key_name = provider_config.api_key_env if provider_config else KEY_ENVIRONMENTS.get(name)
    if not key_name:
        raise ProviderError("Configure api_key_env for this provider")
    api_key = os.environ.get(key_name, "")
    if not api_key:
        raise ProviderError(f"The environment variable {key_name} is not set")
    base_url = (
        str(provider_config.base_url) if provider_config and provider_config.base_url else None
    )
    return AIProvider(name, model, api_key, base_url, transport)


def provider_status(config: AppConfig) -> list[dict[str, object]]:
    names = list(dict.fromkeys([*KEY_ENVIRONMENTS, *config.providers]))
    result = []
    for name in names:
        provider_config = config.providers.get(name)
        key_name = provider_config.api_key_env if provider_config else KEY_ENVIRONMENTS.get(name)
        result.append(
            {
                "name": name,
                "configured": name in KEY_ENVIRONMENTS or provider_config is not None,
                "key_present": bool(key_name and os.environ.get(key_name)),
                "api_key_env": key_name,
                "base_url": str(provider_config.base_url)
                if provider_config and provider_config.base_url
                else None,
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
