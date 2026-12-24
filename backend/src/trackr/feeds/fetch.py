from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

from trackr.feeds.security import validate_public_url


@dataclass(frozen=True)
class FetchResult:
    body: bytes
    etag: str | None
    last_modified: str | None
    not_modified: bool = False


class FetchError(Exception):
    pass


class SafeFetcher:
    def __init__(
        self, timeout_seconds: float = 20, max_redirects: int = 5, transport: Any | None = None
    ) -> None:
        self.timeout = httpx.Timeout(timeout_seconds)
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
        current_url = url
        headers = {
            "User-Agent": "trackr/0.1",
            "Accept": (
                "application/atom+xml, application/rss+xml, application/xml, text/xml, "
                "text/html, image/*"
            ),
        }
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=False,
            trust_env=False,
            transport=self.transport,
        ) as client:
            for redirect_count in range(self.max_redirects + 1):
                validate_public_url(current_url)
                hostname = (urlsplit(current_url).hostname or "").casefold()
                lock = self._host_locks.get(hostname)
                if lock is None:
                    lock = asyncio.Lock()
                    self._host_locks[hostname] = lock
                try:
                    async with lock:
                        async with client.stream("GET", current_url, headers=headers) as response:
                            if response.status_code == 304:
                                return FetchResult(
                                    b"",
                                    response.headers.get("etag") or etag,
                                    response.headers.get("last-modified") or last_modified,
                                    True,
                                )
                            if response.status_code in {301, 302, 303, 307, 308}:
                                location = response.headers.get("location")
                                if not location or redirect_count >= self.max_redirects:
                                    raise FetchError("redirect limit exceeded")
                                current_url = urljoin(current_url, location)
                                continue
                            response.raise_for_status()
                            length = response.headers.get("content-length")
                            if length and int(length) > max_bytes:
                                raise FetchError("response exceeds the configured size limit")
                            chunks: list[bytes] = []
                            size = 0
                            async for chunk in response.aiter_bytes():
                                size += len(chunk)
                                if size > max_bytes:
                                    raise FetchError("response exceeds the configured size limit")
                                chunks.append(chunk)
                            return FetchResult(
                                b"".join(chunks),
                                response.headers.get("etag"),
                                response.headers.get("last-modified"),
                            )
                except (httpx.HTTPError, OSError, ValueError) as error:
                    if isinstance(error, FetchError):
                        raise
                    raise FetchError(str(error)) from error
        raise FetchError("redirect limit exceeded")
