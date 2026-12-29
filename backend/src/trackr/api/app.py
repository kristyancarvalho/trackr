import asyncio
import hmac
import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from alembic import command
from alembic.config import Config
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import BackgroundTasks, Body, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from trackr.ai.providers import (
    ProviderError,
    create_provider,
    is_known_provider,
    list_models,
    provider_status,
)
from trackr.ai.secrets import KeyStore
from trackr.ai.service import AIService
from trackr.api.events import Event, EventBus
from trackr.api.schemas import (
    ArticlePatch,
    HighlightCreate,
    HighlightPatch,
    NoteCreate,
    NotePatch,
    OpmlImport,
    ProfileName,
    SourceCreate,
    SourcePatch,
    TagCreate,
    TagPatch,
    TranslationCreate,
)
from trackr.articles.filters import ArticleFilters
from trackr.articles.retention import PurgeService
from trackr.articles.service import get_article, list_articles, update_article
from trackr.config.store import ConfigStore, ConfigurationError
from trackr.db.models import Article, Image
from trackr.db.session import create_database_engine, create_session_factory
from trackr.feeds.collector import CollectionReport, FeedCollector, seed_sources
from trackr.media.cache import ImageCache, ImageCacheError, image_variant
from trackr.memory import release_memory
from trackr.notes.service import (
    AnnotationError,
    create_highlight,
    create_note,
    delete_highlight,
    delete_note,
    list_notes,
    update_highlight,
    update_note,
)
from trackr.profiles.config import UnknownProfileError
from trackr.profiles.opml import OpmlError
from trackr.profiles.service import LastProfileError, ProfileService
from trackr.ranking.scorer import rank_articles
from trackr.sources.service import SourceService
from trackr.tags.service import create_tag, delete_tag, list_tags, update_tag

logger = logging.getLogger("trackr.api")
STARTUP_COLLECTION_DELAY = timedelta(seconds=15)
MAXIMUM_KEY_LENGTH = 500
NOTIFICATION_TITLES = 3


def newest_article_id(session_factory: sessionmaker[Session]) -> int:
    with session_factory() as session:
        return session.scalar(select(func.max(Article.id))) or 0


def visible_since(
    session_factory: sessionmaker[Session], article_id: int, min_score: int
) -> tuple[int, list[str]]:
    conditions = (Article.id > article_id, Article.score >= min_score)
    with session_factory() as session:
        total = session.scalar(select(func.count()).select_from(Article).where(*conditions)) or 0
        titles = session.scalars(
            select(Article.title)
            .where(*conditions)
            .order_by(Article.score.desc(), Article.id.desc())
            .limit(NOTIFICATION_TITLES)
        ).all()
    return total, list(titles)


async def collect_and_rank(
    collector: FeedCollector,
    session_factory: sessionmaker[Session],
    manager: ConfigStore,
    event_bus: EventBus,
) -> tuple[CollectionReport, int]:
    newest = await asyncio.to_thread(newest_article_id, session_factory)
    await asyncio.to_thread(seed_sources, session_factory, manager)
    report = await collector.collect_all()
    ranked_articles = await asyncio.to_thread(rank_articles, session_factory, manager.current)
    new_articles, titles = await asyncio.to_thread(
        visible_since, session_factory, newest, manager.current().ranking.min_score
    )
    await asyncio.to_thread(release_memory)
    event_bus.publish(
        "collection.finished",
        {
            "processed_sources": report.processed_sources,
            "collected_articles": report.collected_articles,
            "failed_sources": list(report.failed_sources),
            "new_articles": new_articles,
            "titles": titles,
        },
    )
    return report, ranked_articles


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    manager = config_store()
    manager.current()
    alembic_path = os.environ.get("TRACKR_ALEMBIC_CONFIG", "/app/alembic.ini")
    command.upgrade(Config(alembic_path), "head")
    engine = create_database_engine()
    session_factory = create_session_factory(engine)
    seed_sources(session_factory, manager)
    media_directory = os.environ.get("TRACKR_MEDIA_DIR", "/media")
    image_cache = ImageCache(Path(media_directory))
    event_bus = EventBus()
    rerank_lock = asyncio.Lock()
    collector = FeedCollector(session_factory, manager, image_cache=image_cache)
    purge_service = PurgeService(session_factory, Path(media_directory))
    purge_service.purge_expired(manager.current().retention)

    async def collect_scheduled() -> None:
        await collect_and_rank(collector, session_factory, manager, event_bus)
        await AIService(session_factory, manager.current(), rerank_lock=rerank_lock).rerank()

    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        collect_scheduled,
        "interval",
        minutes=manager.current().collection.interval_minutes,
        id="collect_sources",
        next_run_time=datetime.now(UTC) + STARTUP_COLLECTION_DELAY,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        purge_service.purge_expired,
        "cron",
        hour=2,
        args=[manager.current().retention],
        id="purge_expired_articles",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.config_store = manager
    application.state.collector = collector
    application.state.image_cache = image_cache
    application.state.source_service = SourceService(session_factory, manager, image_cache)
    application.state.purge_service = purge_service
    application.state.profile_service = ProfileService(session_factory, manager)
    application.state.scheduler = scheduler
    application.state.event_bus = event_bus
    application.state.rerank_lock = rerank_lock
    application.state.ranking_queue = asyncio.Lock()
    application.state.ranking_requests = 0
    application.state.translation_locks = {}
    application.state.summary_locks = {}
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)
        engine.dispose()


app = FastAPI(title="trackr", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@lru_cache(maxsize=1)
def config_store() -> ConfigStore:
    return ConfigStore.from_environment()


def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
    expected = os.environ.get("TRACKR_TOKEN", "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail={"code": "server_not_configured", "message": "API token is not configured"},
        )
    scheme, separator, supplied = (authorization or "").partition(" ")
    if (
        scheme.casefold() != "bearer"
        or not separator
        or not hmac.compare_digest(supplied, expected)
    ):
        raise HTTPException(
            status_code=401,
            detail={"code": "unauthorized", "message": "A valid bearer token is required"},
        )


@app.exception_handler(HTTPException)
async def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    error_detail = error.detail
    if isinstance(error_detail, dict) and "code" in error_detail and "message" in error_detail:
        detail: dict[str, Any] = error_detail
    else:
        detail = {"code": "request_failed", "message": str(error_detail)}
    return JSONResponse(
        status_code=error.status_code, content={"error": detail}, headers=error.headers
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "invalid_request", "message": str(error)}},
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    logger.error("request failed", exc_info=error)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "An unexpected error occurred"}},
    )


@app.exception_handler(UnknownProfileError)
async def handle_unknown_profile(request: Request, error: UnknownProfileError) -> JSONResponse:
    return JSONResponse(
        status_code=404, content={"error": {"code": "not_found", "message": "Profile not found"}}
    )


def rank_current(request: Request) -> None:
    rank_articles(request.app.state.session_factory, request.app.state.config_store.current)


async def rank_after_change(application: FastAPI) -> None:
    application.state.ranking_requests += 1
    request_number = application.state.ranking_requests
    async with application.state.ranking_queue:
        if request_number != application.state.ranking_requests:
            return
        await asyncio.to_thread(
            rank_articles,
            application.state.session_factory,
            application.state.config_store.current,
        )
    application.state.event_bus.publish("articles.ranked", {})


@app.get("/profiles", dependencies=[Depends(require_token)])
def get_profiles(request: Request) -> dict[str, Any]:
    return {"data": request.app.state.profile_service.list()}


@app.post("/profiles", dependencies=[Depends(require_token)], status_code=201)
def post_profile(value: ProfileName, request: Request) -> dict[str, Any]:
    try:
        profile = request.app.state.profile_service.create(value.name)
    except (ConfigurationError, ValidationError) as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_profile", "message": str(error)}
        ) from error
    return {"data": profile}


@app.patch("/profiles/{profile_id}", dependencies=[Depends(require_token)])
def patch_profile(profile_id: str, value: ProfileName, request: Request) -> dict[str, Any]:
    try:
        profile = request.app.state.profile_service.rename(profile_id, value.name)
    except UnknownProfileError:
        raise
    except (ConfigurationError, ValidationError) as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_profile", "message": str(error)}
        ) from error
    return {"data": profile}


@app.delete("/profiles/{profile_id}", dependencies=[Depends(require_token)])
def remove_profile(profile_id: str, request: Request) -> dict[str, Any]:
    try:
        request.app.state.profile_service.delete(profile_id)
    except LastProfileError as error:
        raise HTTPException(
            status_code=409, detail={"code": "last_profile", "message": str(error)}
        ) from error
    rank_current(request)
    return {"data": {"deleted": True}}


def set_profile_source(
    profile_id: str, source_id: int, member: bool, request: Request
) -> dict[str, Any]:
    if not request.app.state.profile_service.set_source(profile_id, source_id, member):
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Source not found"}
        )
    rank_current(request)
    return {"data": {"member": member}}


@app.put("/profiles/{profile_id}/sources/{source_id}", dependencies=[Depends(require_token)])
def put_profile_source(profile_id: str, source_id: int, request: Request) -> dict[str, Any]:
    return set_profile_source(profile_id, source_id, True, request)


@app.delete("/profiles/{profile_id}/sources/{source_id}", dependencies=[Depends(require_token)])
def delete_profile_source(profile_id: str, source_id: int, request: Request) -> dict[str, Any]:
    return set_profile_source(profile_id, source_id, False, request)


@app.post("/profiles/{profile_id}/opml", dependencies=[Depends(require_token)])
def post_opml(profile_id: str, value: OpmlImport, request: Request) -> dict[str, Any]:
    try:
        counts = request.app.state.profile_service.import_opml(profile_id, value.content)
    except OpmlError as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_opml", "message": str(error)}
        ) from error
    except UnknownProfileError:
        raise
    except (ConfigurationError, ValidationError) as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_source", "message": str(error)}
        ) from error
    rank_current(request)
    return {"data": counts}


@app.get("/health")
def health() -> dict[str, dict[str, str]]:
    return {"data": {"status": "ok"}}


@app.get("/config", dependencies=[Depends(require_token)])
def get_config() -> dict[str, Any]:
    try:
        return {"data": config_store().current().model_dump(mode="json", exclude_none=True)}
    except ConfigurationError as error:
        raise HTTPException(
            status_code=500, detail={"code": "invalid_config", "message": str(error)}
        ) from error


@app.patch("/config", dependencies=[Depends(require_token)])
def patch_config(changes: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        updated = request.app.state.config_store.update(changes)
    except ConfigurationError as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_config", "message": str(error)}
        ) from error
    request.app.state.scheduler.reschedule_job(
        "collect_sources", trigger="interval", minutes=updated.collection.interval_minutes
    )
    request.app.state.scheduler.modify_job("purge_expired_articles", args=[updated.retention])
    return {"data": updated.model_dump(mode="json", exclude_none=True)}


@app.get("/articles", dependencies=[Depends(require_token)])
def get_articles(request: Request, filters: Annotated[ArticleFilters, Query()]) -> dict[str, Any]:
    manager: ConfigStore = request.app.state.config_store
    filters.default_min_score = manager.current().ranking.min_score
    return {"data": list_articles(request.app.state.session_factory, filters)}


@app.get("/articles/{article_id}", dependencies=[Depends(require_token)])
def get_article_detail(article_id: int, request: Request) -> dict[str, Any]:
    article = get_article(request.app.state.session_factory, article_id)
    if article is None:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Article not found"}
        )
    return {"data": article}


@app.patch("/articles/{article_id}", dependencies=[Depends(require_token)])
def patch_article(article_id: int, changes: ArticlePatch, request: Request) -> dict[str, Any]:
    updates = changes.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "empty_update",
                "message": "At least one article field must be provided",
            },
        )
    article = update_article(request.app.state.session_factory, article_id, updates)
    if article is None:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Article not found"}
        )
    return {"data": article}


@app.post("/collect", dependencies=[Depends(require_token)])
async def collect_now(request: Request) -> dict[str, Any]:
    report, ranked_articles = await collect_and_rank(
        request.app.state.collector,
        request.app.state.session_factory,
        request.app.state.config_store,
        request.app.state.event_bus,
    )
    rerank = await AIService(
        request.app.state.session_factory,
        request.app.state.config_store.current(),
        rerank_lock=request.app.state.rerank_lock,
    ).rerank()
    return {
        "data": {
            "processed_sources": report.processed_sources,
            "collected_articles": report.collected_articles,
            "ranked_articles": ranked_articles,
            "ai_rerank": rerank,
            "unchanged_sources": report.unchanged_sources,
            "failed_sources": list(report.failed_sources),
        }
    }


@app.get("/providers", dependencies=[Depends(require_token)])
def get_providers(request: Request) -> dict[str, Any]:
    return {"data": provider_status(request.app.state.config_store.current())}


def require_provider(name: str, request: Request) -> None:
    if not is_known_provider(request.app.state.config_store.current(), name):
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Provider not found"}
        )


@app.put("/providers/{name}/key", dependencies=[Depends(require_token)])
def put_provider_key(
    name: str, value: Annotated[dict[str, Any], Body()], request: Request
) -> dict[str, Any]:
    require_provider(name, request)
    key = value.get("key")
    if not isinstance(key, str) or not 0 < len(key.strip()) <= MAXIMUM_KEY_LENGTH:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_key", "message": "Provide an API key"}
        )
    KeyStore().set(name, key.strip())
    return {"data": {"stored": True}}


@app.delete("/providers/{name}/key", dependencies=[Depends(require_token)])
def delete_provider_key(name: str, request: Request) -> dict[str, Any]:
    require_provider(name, request)
    KeyStore().delete(name)
    return {"data": {"deleted": True}}


@app.get("/providers/{name}/models", dependencies=[Depends(require_token)])
async def get_provider_models(name: str, request: Request) -> dict[str, Any]:
    require_provider(name, request)
    try:
        models = await list_models(request.app.state.config_store.current(), name)
    except ProviderError as error:
        raise HTTPException(
            status_code=503, detail={"code": "provider_unavailable", "message": str(error)}
        ) from error
    return {"data": models}


@app.post("/providers/test", dependencies=[Depends(require_token)])
async def test_provider(request: Request) -> dict[str, Any]:
    try:
        provider = create_provider(request.app.state.config_store.current())
        await provider.complete("Reply with the single word OK.", "OK?")
    except ProviderError as error:
        raise HTTPException(
            status_code=503, detail={"code": "provider_unavailable", "message": str(error)}
        ) from error
    return {"data": {"ok": True}}


@app.post(
    "/articles/{article_id}/translations", dependencies=[Depends(require_token)], status_code=201
)
async def post_translation(
    article_id: int, value: TranslationCreate, request: Request
) -> dict[str, Any]:
    service = AIService(
        request.app.state.session_factory,
        request.app.state.config_store.current(),
        rerank_lock=request.app.state.rerank_lock,
    )
    lock = request.app.state.translation_locks.setdefault(
        (article_id, value.language), asyncio.Lock()
    )
    try:
        async with lock:
            translation, created = await service.translate(
                article_id,
                value.language,
                lambda progress: request.app.state.event_bus.publish(
                    "translation.progress", progress
                ),
            )
    except LookupError as error:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": str(error)}
        ) from error
    except ProviderError as error:
        raise HTTPException(
            status_code=503, detail={"code": "provider_unavailable", "message": str(error)}
        ) from error
    if created:
        request.app.state.event_bus.publish(
            "translation.finished", {"article_id": article_id, "language": value.language}
        )
    return {"data": {**translation, "cached": not created}}


@app.post("/articles/{article_id}/summary", dependencies=[Depends(require_token)], status_code=201)
async def post_summary(
    article_id: int, value: TranslationCreate, request: Request
) -> dict[str, Any]:
    service = AIService(
        request.app.state.session_factory, request.app.state.config_store.current()
    )
    lock = request.app.state.summary_locks.setdefault(
        (article_id, value.language), asyncio.Lock()
    )
    try:
        async with lock:
            summary, created = await service.summarize(article_id, value.language)
    except LookupError as error:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": str(error)}
        ) from error
    except ProviderError as error:
        raise HTTPException(
            status_code=503, detail={"code": "provider_unavailable", "message": str(error)}
        ) from error
    return {"data": {**summary, "cached": not created}}


@app.get("/media/{image_id}", dependencies=[Depends(require_token)])
def get_media(
    image_id: int,
    request: Request,
    thumbnail: bool = False,
    size: Literal["reader"] | None = None,
) -> Response:
    with request.app.state.session_factory() as session:
        image = session.get(Image, image_id)
        if image is None:
            raise HTTPException(
                status_code=404, detail={"code": "not_found", "message": "Image not found"}
            )
        try:
            path = request.app.state.image_cache.resolve(image.file_path)
        except ImageCacheError as error:
            raise HTTPException(
                status_code=500, detail={"code": "invalid_media_path", "message": str(error)}
            ) from error
        media_type = image.media_type
    if not path.is_file():
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Image file not found"}
        )
    kind = "thumbnail" if thumbnail else size
    if kind is None:
        return FileResponse(path, media_type=media_type)
    variant = image_variant(path, kind)
    if variant == path:
        return FileResponse(path, media_type=media_type)
    variant_type = "image/png" if variant.suffix == ".png" else "image/jpeg"
    return FileResponse(variant, media_type=variant_type)


@app.get("/sources", dependencies=[Depends(require_token)])
def get_sources(request: Request, profile: str | None = None) -> dict[str, Any]:
    return {"data": request.app.state.source_service.list(profile)}


@app.post("/sources", dependencies=[Depends(require_token)], status_code=201)
def post_source(value: SourceCreate, request: Request) -> dict[str, Any]:
    try:
        source = request.app.state.source_service.create(value.model_dump())
    except UnknownProfileError:
        raise
    except (ConfigurationError, ValidationError) as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_source", "message": str(error)}
        ) from error
    return {"data": source}


@app.patch("/sources/{source_id}", dependencies=[Depends(require_token)])
def patch_source(source_id: int, changes: SourcePatch, request: Request) -> dict[str, Any]:
    updates = changes.model_dump(exclude_unset=True, exclude_none=True)
    try:
        source = request.app.state.source_service.update(source_id, updates)
    except (ConfigurationError, ValidationError) as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_source", "message": str(error)}
        ) from error
    if source is None:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Source not found"}
        )
    return {"data": source}


@app.delete("/sources/{source_id}", dependencies=[Depends(require_token)])
def delete_source(source_id: int, request: Request) -> dict[str, Any]:
    deleted = request.app.state.source_service.delete(source_id)
    if not deleted:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Source not found"}
        )
    return {"data": {"deleted": True}}


@app.get("/tags", dependencies=[Depends(require_token)])
def get_tags(request: Request, profile: str | None = None) -> dict[str, Any]:
    return {"data": list_tags(request.app.state.session_factory, profile)}


@app.post("/tags", dependencies=[Depends(require_token)], status_code=201)
def post_tag(
    value: TagCreate, request: Request, background: BackgroundTasks
) -> dict[str, Any]:
    try:
        tag = create_tag(
            request.app.state.session_factory,
            request.app.state.config_store,
            value.model_dump(exclude={"profile"}),
            value.profile,
        )
    except UnknownProfileError:
        raise
    except (ConfigurationError, ValidationError) as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_tag", "message": str(error)}
        ) from error
    background.add_task(rank_after_change, request.app)
    return {"data": tag}


@app.patch("/tags/{tag_id}", dependencies=[Depends(require_token)])
def patch_tag(
    tag_id: int, changes: TagPatch, request: Request, background: BackgroundTasks
) -> dict[str, Any]:
    try:
        tag = update_tag(
            request.app.state.session_factory,
            request.app.state.config_store,
            tag_id,
            changes.model_dump(exclude_unset=True, exclude_none=True),
        )
    except (ConfigurationError, ValidationError) as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_tag", "message": str(error)}
        ) from error
    if tag is None:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Tag not found"}
        )
    background.add_task(rank_after_change, request.app)
    return {"data": tag}


@app.delete("/tags/{tag_id}", dependencies=[Depends(require_token)])
def remove_tag(tag_id: int, request: Request, background: BackgroundTasks) -> dict[str, Any]:
    if not delete_tag(request.app.state.session_factory, request.app.state.config_store, tag_id):
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Tag not found"}
        )
    background.add_task(rank_after_change, request.app)
    return {"data": {"deleted": True}}


@app.get("/events", dependencies=[Depends(require_token)])
async def events(request: Request) -> StreamingResponse:
    event_bus: EventBus = request.app.state.event_bus
    subscriber = event_bus.subscribe()

    async def stream() -> AsyncIterator[str]:
        try:
            while not await request.is_disconnected():
                try:
                    event: Event = await asyncio.wait_for(subscriber.get(), timeout=15)
                except TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                payload = json.dumps(event.payload, ensure_ascii=False, separators=(",", ":"))
                yield f"event: {event.name}\ndata: {payload}\n\n"
        finally:
            event_bus.unsubscribe(subscriber)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post(
    "/articles/{article_id}/highlights", dependencies=[Depends(require_token)], status_code=201
)
def post_highlight(article_id: int, value: HighlightCreate, request: Request) -> dict[str, Any]:
    try:
        highlight = create_highlight(
            request.app.state.session_factory, article_id, value.model_dump()
        )
    except LookupError as error:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": str(error)}
        ) from error
    except AnnotationError as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_highlight", "message": str(error)}
        ) from error
    return {"data": highlight}


@app.patch("/highlights/{highlight_id}", dependencies=[Depends(require_token)])
def patch_highlight(highlight_id: int, changes: HighlightPatch, request: Request) -> dict[str, Any]:
    try:
        highlight = update_highlight(
            request.app.state.session_factory,
            highlight_id,
            changes.model_dump(exclude_unset=True, exclude_none=True),
        )
    except AnnotationError as error:
        raise HTTPException(
            status_code=422, detail={"code": "invalid_highlight", "message": str(error)}
        ) from error
    if highlight is None:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Highlight not found"}
        )
    return {"data": highlight}


@app.delete("/highlights/{highlight_id}", dependencies=[Depends(require_token)])
def remove_highlight(highlight_id: int, request: Request) -> dict[str, Any]:
    if not delete_highlight(request.app.state.session_factory, highlight_id):
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Highlight not found"}
        )
    return {"data": {"deleted": True}}


@app.get("/notes", dependencies=[Depends(require_token)])
def get_notes(request: Request) -> dict[str, Any]:
    return {"data": list_notes(request.app.state.session_factory)}


@app.post("/articles/{article_id}/notes", dependencies=[Depends(require_token)], status_code=201)
def post_note(article_id: int, value: NoteCreate, request: Request) -> dict[str, Any]:
    try:
        note = create_note(request.app.state.session_factory, article_id, value.model_dump())
    except LookupError as error:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": str(error)}
        ) from error
    return {"data": note}


@app.patch("/notes/{note_id}", dependencies=[Depends(require_token)])
def patch_note(note_id: int, changes: NotePatch, request: Request) -> dict[str, Any]:
    try:
        note = update_note(
            request.app.state.session_factory,
            note_id,
            {
                key: value
                for key, value in changes.model_dump(exclude_unset=True).items()
                if key != "markdown" or value is not None
            },
        )
    except LookupError as error:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": str(error)}
        ) from error
    if note is None:
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Note not found"}
        )
    return {"data": note}


@app.delete("/notes/{note_id}", dependencies=[Depends(require_token)])
def remove_note(note_id: int, request: Request) -> dict[str, Any]:
    if not delete_note(request.app.state.session_factory, note_id):
        raise HTTPException(
            status_code=404, detail={"code": "not_found", "message": "Note not found"}
        )
    return {"data": {"deleted": True}}
