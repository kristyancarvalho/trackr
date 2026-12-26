from __future__ import annotations

import argparse
import asyncio
import gc
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

SOURCES = 90
ITEMS_PER_SOURCE = 10
STORED_ARTICLES = 1500
IMAGES_PER_PAGE = 2
LARGE_IMAGE_EVERY = 40
LATENCY_SECONDS = 0.03
OPENED_IMAGES = 16
READER_THREADS = 8
PUBLIC_ADDRESS = "93.184.216.34"
WORDS = (
    "kernel release memory driver update security package desktop compiler network "
    "filesystem scheduler patch performance library project community support feature"
).split()


def status_megabytes(field: str) -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(field):
            return round(int(line.split()[1]) / 1024, 1)
    return 0.0


def reset_peak() -> None:
    Path("/proc/self/clear_refs").write_text("5")


def sentence(seed: int, length: int = 18) -> str:
    chooser = random.Random(seed)
    return " ".join(chooser.choice(WORDS) for _ in range(length)).capitalize() + "."


def paragraphs(seed: int, count: int) -> str:
    return "".join(
        f"<p>{sentence(seed * 100 + index)} {sentence(seed * 100 + index + 50)}</p>"
        for index in range(count)
    )


def write_fixtures(directory: Path) -> None:
    from PIL import Image

    def noise(size: tuple[int, int]) -> Any:
        small = Image.effect_noise((size[0] // 8, size[1] // 8), 40)
        return small.resize(size).convert("RGB")

    noise((1600, 900)).save(directory / "common.jpg", "JPEG", quality=85)
    noise((6400, 5000)).save(directory / "large.jpg", "JPEG", quality=80)
    noise((4000, 3000)).convert("RGBA").save(directory / "large.png", "PNG")


def feed(host: str, number: int) -> bytes:
    published = format_datetime(datetime.now(UTC) - timedelta(hours=1))
    items = "".join(
        f"<item><title>{sentence(number * 1000 + item, 8)}</title>"
        f"<link>https://{host}/article/{item}</link>"
        f"<pubDate>{published}</pubDate>"
        f"<description>{sentence(number * 1000 + item, 6)}</description></item>"
        for item in range(ITEMS_PER_SOURCE)
    )
    return f'<rss version="2.0"><channel><title>{host}</title>{items}</channel></rss>'.encode()


def page(number: int, item: int) -> bytes:
    images = "".join(
        f'<figure><img src="/image/{item * IMAGES_PER_PAGE + index}.jpg" alt="figure"></figure>'
        for index in range(IMAGES_PER_PAGE)
    )
    links = "".join(
        f'<li><a href="/menu/{index}">{sentence(index, 4)}</a></li>' for index in range(600)
    )
    return (
        f"<html><head><title>{sentence(number * 1000 + item, 8)}</title></head><body>"
        f"<nav><ul>{links}</ul></nav><article><h1>{sentence(item, 8)}</h1>"
        f"{paragraphs(number * 100 + item, 15)}{images}{paragraphs(number * 100 + item + 7, 15)}"
        f'<pre><code class="language-python">def main():\n    return {item}</code></pre>'
        f"</article><footer><ul>{links}</ul></footer></body></html>"
    ).encode()


def transport(fixtures: Path) -> Any:
    import httpx

    async def handle(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(LATENCY_SECONDS)
        host = request.headers["host"]
        number = int(host.split(".")[0].removeprefix("source"))
        parts = request.url.path.strip("/").split("/")
        if parts[0] == "feed":
            return httpx.Response(200, content=feed(host, number))
        if parts[0] == "article":
            return httpx.Response(200, content=page(number, int(parts[1])))
        index = number * ITEMS_PER_SOURCE * IMAGES_PER_PAGE + int(parts[1].split(".")[0])
        if index % LARGE_IMAGE_EVERY == 0:
            name = "large.png" if index % (LARGE_IMAGE_EVERY * 3) == 0 else "large.jpg"
        else:
            name = "common.jpg"
        return httpx.Response(200, content=(fixtures / name).read_bytes())

    return httpx.MockTransport(handle)


def write_configuration(directory: Path) -> Path:
    names = [f"Source {number}" for number in range(SOURCES)]
    lines = []
    for number, name in enumerate(names):
        lines.append(
            f'[[sources]]\nname = "{name}"\nurl = "https://source{number}.example/feed"\n'
            'language = "en"\n'
        )
    lines.append(
        '[[profiles]]\nid = "technology"\nname = "Technology"\ncatalog = false\n'
        f"sources = {json.dumps(names)}\n"
        '[[profiles.tags]]\nname = "kernel"\nkeywords = ["kernel", "driver"]\n'
    )
    path = directory / "trackr.toml"
    path.write_text("\n".join(lines))
    return path


def store_articles(session_factory: Any) -> None:
    from sqlalchemy import select

    from trackr.db.models import Article, Source

    with session_factory() as session:
        sources = session.scalars(select(Source.id)).all()
        for number in range(STORED_ARTICLES):
            body = paragraphs(number, 25)
            session.add(
                Article(
                    source_id=sources[number % len(sources)],
                    canonical_url=f"https://stored.example/{number}",
                    url_hash=f"{number:064d}",
                    title=sentence(number + 5_000_000, 9),
                    language="en",
                    summary=sentence(number),
                    html=body,
                    text=body.replace("<p>", "").replace("</p>", "\n\n"),
                    published_at=datetime.now(UTC) - timedelta(hours=number % 100),
                    collected_at=datetime.now(UTC) - timedelta(hours=number % 100),
                )
            )
        session.commit()


async def measure(directory: Path, fixtures: Path) -> dict[str, float]:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import func, select

    import trackr.api.app as application
    import trackr.feeds.fetch as fetch
    from trackr.api.events import EventBus
    from trackr.articles.filters import ArticleFilters
    from trackr.articles.service import list_articles
    from trackr.config.store import ConfigStore
    from trackr.db.models import Article, Image
    from trackr.db.session import create_database_engine, create_session_factory
    from trackr.feeds.collector import FeedCollector, seed_sources
    from trackr.feeds.parser import detect_language
    from trackr.media.cache import ImageCache, image_variant
    from trackr.ranking.scorer import rank_articles

    patch.object(fetch, "resolve_public_address", return_value=PUBLIC_ADDRESS).start()
    command.upgrade(Config(str(Path(__file__).parent.parent / "alembic.ini")), "head")
    manager = ConfigStore(Path(os.environ["TRACKR_CONFIG_PATH"]))
    session_factory = create_session_factory(create_database_engine())
    seed_sources(session_factory, manager)
    store_articles(session_factory)
    detect_language("a plain english sentence used only to load the language profiles", "en")
    fetcher = fetch.SafeFetcher(transport=transport(fixtures))
    cache = ImageCache(directory / "media", fetcher)
    collector = FeedCollector(session_factory, manager, fetcher, cache)
    gc.collect()
    result = {"idle_mb": status_megabytes("VmRSS")}

    reset_peak()
    started = time.monotonic()
    await application.collect_and_rank(collector, session_factory, manager, EventBus())
    result["collection_seconds"] = round(time.monotonic() - started, 1)
    result["collection_peak_mb"] = status_megabytes("VmHWM")
    gc.collect()
    result["after_collection_mb"] = status_megabytes("VmRSS")

    reset_peak()
    started = time.monotonic()
    rank_articles(session_factory, manager.current())
    result["ranking_seconds"] = round(time.monotonic() - started, 1)
    result["ranking_peak_mb"] = status_megabytes("VmHWM")

    with session_factory() as session:
        large = session.scalars(
            select(Image.file_path).where(Image.width > 1600).limit(OPENED_IMAGES)
        ).all()
    reset_peak()
    with ThreadPoolExecutor(READER_THREADS) as readers:
        list(readers.map(lambda path: image_variant(cache.resolve(path), "reader"), large))
    result["reader_peak_mb"] = status_megabytes("VmHWM")

    list_articles(session_factory, ArticleFilters(limit=100))
    gc.collect()
    result["settled_mb"] = status_megabytes("VmRSS")
    with session_factory() as session:
        result["articles"] = session.scalar(select(func.count()).select_from(Article)) or 0
        result["images"] = session.scalar(select(func.count()).select_from(Image)) or 0
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", type=Path)
    parser.add_argument("--work", type=Path, default=Path.home() / ".cache")
    arguments = parser.parse_args()
    if arguments.fixtures:
        write_fixtures(arguments.fixtures)
        return
    arguments.work.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="trackr-benchmark-", dir=arguments.work))
    try:
        subprocess.run([sys.executable, __file__, "--fixtures", str(directory)], check=True)
        os.environ["TRACKR_CONFIG_PATH"] = str(write_configuration(directory))
        os.environ["TRACKR_DATA_DIR"] = str(directory)
        os.environ["TRACKR_DEFAULT_SOURCES_PATH"] = str(directory / "none.toml")
        print(json.dumps(asyncio.run(measure(directory, directory)), indent=2))
    finally:
        shutil.rmtree(directory, ignore_errors=True)


if __name__ == "__main__":
    main()
