from __future__ import annotations

import io
import os
import tempfile
import threading
import warnings
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import httpx
from PIL import Image as PillowImage
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from trackr.db.models import Image
from trackr.feeds.fetch import FetchError, SafeFetcher

ALLOWED_FORMATS: Final[dict[str, tuple[str, str]]] = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
    "GIF": ("image/gif", "gif"),
    "AVIF": ("image/avif", "avif"),
}
MAX_IMAGE_PIXELS: Final[int] = 40_000_000
THUMBNAIL_SIZE: Final[tuple[int, int]] = (360, 240)
THUMBNAIL_QUALITY: Final[int] = 82


class ImageCacheError(Exception):
    pass


READER_WIDTH = 1440
MINIMUM_IMAGE = (48, 32)
VARIANT_QUALITY = 85
DECODING = threading.Lock()


def image_variant(path: Path, kind: str) -> Path:
    with DECODING:
        return _image_variant(path, kind)


def _image_variant(path: Path, kind: str) -> Path:
    for suffix in (".jpg", ".png"):
        existing = path.with_name(f"{path.stem}.{kind}{suffix}")
        if existing.is_file():
            return existing
    with PillowImage.open(path) as image:
        if kind == "reader" and image.width <= READER_WIDTH:
            return path
        transparent = image.has_transparency_data
        image.thumbnail(THUMBNAIL_SIZE if kind == "thumbnail" else (READER_WIDTH, image.height))
        suffix = ".png" if transparent else ".jpg"
        target = path.with_name(f"{path.stem}.{kind}{suffix}")
        output = io.BytesIO()
        if transparent:
            image.convert("RGBA").save(output, "PNG")
        else:
            quality = THUMBNAIL_QUALITY if kind == "thumbnail" else VARIANT_QUALITY
            image.convert("RGB").save(output, "JPEG", quality=quality)
    descriptor, temporary_name = tempfile.mkstemp(prefix=".variant-", dir=path.parent)
    with os.fdopen(descriptor, "wb") as variant:
        variant.write(output.getvalue())
    os.replace(temporary_name, target)
    return target


class ImageCache:
    def __init__(self, media_directory: Path, fetcher: SafeFetcher | None = None) -> None:
        self.media_directory = media_directory.resolve()
        self.fetcher = fetcher or SafeFetcher()

    async def download_for_article(
        self,
        session_factory: sessionmaker[Session],
        article_id: int,
        urls: Sequence[str],
        max_bytes: int,
    ) -> int:
        saved = 0
        for url in dict.fromkeys(urls):
            try:
                with session_factory() as session:
                    existing = session.scalar(
                        select(Image.id).where(
                            Image.article_id == article_id, Image.original_url == url
                        )
                    )
                if existing is not None:
                    continue
                result = await self.fetcher.get(url, max_bytes)
                media_type, extension, width, height = self._inspect(result.body)
                if width < MINIMUM_IMAGE[0] or height < MINIMUM_IMAGE[1]:
                    continue
                file_path = self._store(article_id, result.body, extension)
                image_variant(self.resolve(file_path), "thumbnail")
                with session_factory() as session:
                    session.add(
                        Image(
                            article_id=article_id,
                            original_url=url,
                            file_path=file_path,
                            media_type=media_type,
                            width=width,
                            height=height,
                        )
                    )
                    session.commit()
                saved += 1
            except (
                FetchError,
                ImageCacheError,
                IntegrityError,
                OSError,
                ValueError,
                httpx.HTTPError,
            ):
                continue
        return saved

    def _inspect(self, payload: bytes) -> tuple[str, str, int, int]:
        if not payload:
            raise ImageCacheError("image response is empty")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", PillowImage.DecompressionBombWarning)
                with PillowImage.open(io.BytesIO(payload)) as image:
                    image_format = image.format or ""
                    dimensions = image.size
                    if dimensions[0] * dimensions[1] > MAX_IMAGE_PIXELS:
                        raise ImageCacheError("image dimensions exceed the safety limit")
                    image.verify()
        except (PillowImage.DecompressionBombError, PillowImage.DecompressionBombWarning) as error:
            raise ImageCacheError("image dimensions exceed the safety limit") from error
        except (OSError, ValueError) as error:
            raise ImageCacheError("response is not a supported image") from error
        media = ALLOWED_FORMATS.get(image_format)
        if media is None:
            raise ImageCacheError("image format is not supported")
        return media[0], media[1], dimensions[0], dimensions[1]

    def _store(self, article_id: int, payload: bytes, extension: str) -> str:
        article_directory = self.media_directory / str(article_id)
        article_directory.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(prefix=".image-", dir=article_directory)
        temporary_path = Path(temporary_name)
        final_path = article_directory / f"{os.path.basename(temporary_name)[7:]}.{extension}"
        try:
            with os.fdopen(descriptor, "wb") as image_file:
                image_file.write(payload)
                image_file.flush()
                os.fsync(image_file.fileno())
            os.replace(temporary_path, final_path)
        except OSError:
            temporary_path.unlink(missing_ok=True)
            raise
        return str(final_path.relative_to(self.media_directory))

    def resolve(self, stored_path: str) -> Path:
        candidate = (self.media_directory / stored_path).resolve()
        if candidate != self.media_directory and self.media_directory not in candidate.parents:
            raise ImageCacheError("stored media path escaped the media directory")
        return candidate
