from __future__ import annotations

import asyncio
import ssl
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.parse import urljoin

import certifi
import httpx

from trackr.feeds.security import resolve_public_address

REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
SIZE_LIMIT_MESSAGE = "response exceeds the configured size limit"
REDIRECT_LIMIT_MESSAGE = "redirect limit exceeded"
ACCEPTED_TYPES = (
    "application/atom+xml, application/rss+xml, application/xml, text/xml, text/html, image/*"
)


@dataclass(frozen=True)
class FetchResult:
    body: bytes
    etag: str | None
    last_modified: str | None
    not_modified: bool = False
    url: str = ""


class FetchError(Exception):
    pass


@lru_cache(maxsize=1)
def tls_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi.where())


class SafeFetcher:
    def __init__(
        self, timeout_seconds: float = 20, max_redirects: int = 5, transport: Any | None = None
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_redirects = max_redirects
        self.transport = transport
        self._host_locks: dict[str, asyncio.Lock] = {}

    async def get(
        self,
        url: str,
        max_bytes: int,
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> FetchResult:
        headers = request_headers(etag, last_modified)
        current_url = url
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds),
            follow_redirects=False,
            trust_env=False,
            verify=tls_context(),
            transport=self.transport,
        ) as client:
            for _ in range(self.max_redirects + 1):
                outcome = await self._attempt(client, current_url, headers, max_bytes)
                if isinstance(outcome, str):
                    current_url = outcome
                elif outcome.not_modified:
                    return keep_validators(outcome, etag, last_modified)
                else:
                    return outcome
        raise FetchError(REDIRECT_LIMIT_MESSAGE)

    async def _attempt(
        self, client: httpx.AsyncClient, url: str, headers: dict[str, str], max_bytes: int
    ) -> FetchResult | str:
        try:
            host = httpx.URL(url).host
            async with self._host_locks.setdefault(host, asyncio.Lock()):
                async with asyncio.timeout(self.timeout_seconds):
                    address = await asyncio.to_thread(resolve_public_address, url)
                    response = await client.send(
                        pinned_request(client, url, address, headers), stream=True
                    )
                    try:
                        return await read_response(url, response, max_bytes)
                    finally:
                        await response.aclose()
        except TimeoutError as error:
            raise FetchError("request timed out") from error
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as error:
            raise FetchError(str(error)) from error


def keep_validators(
    outcome: FetchResult, etag: str | None, last_modified: str | None
) -> FetchResult:
    return FetchResult(
        body=outcome.body,
        etag=outcome.etag or etag,
        last_modified=outcome.last_modified or last_modified,
        not_modified=outcome.not_modified,
        url=outcome.url,
    )


def request_headers(etag: str | None, last_modified: str | None) -> dict[str, str]:
    headers = {"User-Agent": "trackr/0.1", "Accept": ACCEPTED_TYPES}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    return headers


def pinned_request(
    client: httpx.AsyncClient, url: str, address: str, headers: dict[str, str]
) -> httpx.Request:
    original = httpx.URL(url)
    return client.build_request(
        "GET",
        original.copy_with(host=address),
        headers={**headers, "Host": original.netloc.decode("ascii")},
        extensions={"sni_hostname": original.raw_host.decode("ascii")},
    )


async def read_response(url: str, response: httpx.Response, max_bytes: int) -> FetchResult | str:
    etag = response.headers.get("etag")
    last_modified = response.headers.get("last-modified")
    if response.status_code == 304:
        return FetchResult(b"", etag, last_modified, True)
    if response.status_code in REDIRECT_STATUSES:
        location = response.headers.get("location")
        if not location:
            raise FetchError(REDIRECT_LIMIT_MESSAGE)
        return urljoin(url, str(location))
    if not response.is_success:
        raise FetchError(f"server returned HTTP {response.status_code}")
    body = await read_limited(response, max_bytes)
    return FetchResult(body, etag, last_modified, url=url)


async def read_limited(response: httpx.Response, max_bytes: int) -> bytes:
    declared = response.headers.get("content-length")
    if declared and int(declared) > max_bytes:
        raise FetchError(SIZE_LIMIT_MESSAGE)
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body.extend(chunk)
        if len(body) > max_bytes:
            raise FetchError(SIZE_LIMIT_MESSAGE)
    return bytes(body)
