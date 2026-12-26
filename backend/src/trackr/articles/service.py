from __future__ import annotations

import re
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import (
    ColumnElement,
    and_,
    column,
    func,
    literal,
    select,
    table,
    text,
    tuple_,
)
from sqlalchemy.orm import Session, selectinload, sessionmaker

from trackr.articles.filters import ArticleFilters
from trackr.db.models import Article, ArticleTag, Highlight, Note, Tag
from trackr.feeds.document import Document, Span, render_document
from trackr.feeds.highlight import highlight
from trackr.feeds.parser import translation_text
from trackr.profiles.membership import profile_condition

COVER_MINIMUM = (300, 150)
SIZE_SUFFIX = re.compile(r"(?:-\d+x\d+|-scaled)?\.[A-Za-z0-9]+$")
ARTICLE_DATE = func.coalesce(Article.published_at, Article.collected_at)


def list_articles(
    session_factory: sessionmaker[Session], filters: ArticleFilters
) -> dict[str, Any]:
    statement = select(Article).options(
        selectinload(Article.source),
        selectinload(Article.tag_links).selectinload(ArticleTag.tag),
        selectinload(Article.images),
    )
    statement = statement.where(*filter_conditions(filters))
    order = sort_date(filters)
    statement = statement.order_by(order.desc(), Article.id.desc()).limit(filters.limit + 1)
    with session_factory() as session:
        articles = session.scalars(statement).unique().all()
        items = articles[: filters.limit]
        next_cursor = str(items[-1].id) if len(articles) > filters.limit and items else None
        return {
            "items": [
                serialize_article(article, include_content=False, profile=filters.profile)
                for article in items
            ],
            "next_cursor": next_cursor,
        }


def sort_date(filters: ArticleFilters) -> ColumnElement[Any]:
    return Article.read_at.expression if filters.history else ARTICLE_DATE


def filter_conditions(filters: ArticleFilters) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [Article.score >= filters.threshold]
    tokens = re.findall(r"[\w-]+", filters.q or "", flags=re.UNICODE)
    if tokens:
        conditions.append(search_condition(tokens))
    if filters.profile:
        conditions.append(profile_condition(filters.profile, filters.keeps_orphans))
    if filters.tag:
        matching = [Tag.name == filters.tag]
        if filters.profile:
            matching.append(Tag.profile == filters.profile)
        conditions.append(Article.tag_links.any(ArticleTag.tag.has(and_(*matching))))
    if filters.source is not None:
        conditions.append(Article.source_id == filters.source)
    if filters.language:
        conditions.append(Article.language == filters.language)
    if filters.saved is not None:
        conditions.append(Article.saved.is_(filters.saved))
    if filters.unread is not None:
        conditions.append(Article.read.is_(not filters.unread))
    if filters.annotated:
        conditions.append(Article.highlights.any() | Article.notes.any())
    if filters.history:
        conditions.append(Article.read_at.is_not(None))
    if filters.cursor is not None:
        conditions.append(after_cursor(sort_date(filters), filters.cursor))
    return conditions


def after_cursor(order: ColumnElement[Any], cursor: int) -> ColumnElement[bool]:
    anchor = select(order).where(Article.id == cursor).scalar_subquery()
    return tuple_(order, Article.id) < tuple_(anchor, literal(cursor))


def search_condition(tokens: list[str]) -> ColumnElement[bool]:
    fts = table("article_fts", column("rowid"))
    matching_ids = (
        select(fts.c.rowid)
        .where(text("article_fts MATCH :fts_query"))
        .params(fts_query=" AND ".join(f'"{token}"' for token in tokens))
    )
    return Article.id.in_(matching_ids)


def get_article(session_factory: sessionmaker[Session], article_id: int) -> dict[str, Any] | None:
    statement = (
        select(Article)
        .where(Article.id == article_id)
        .options(
            selectinload(Article.source),
            selectinload(Article.tag_links).selectinload(ArticleTag.tag),
            selectinload(Article.images),
            selectinload(Article.translations),
            selectinload(Article.highlights),
            selectinload(Article.summaries),
            selectinload(Article.notes),
        )
    )
    with session_factory() as session:
        article = session.scalar(statement)
        if article is None:
            return None
        return serialize_article(article, include_content=True)


def update_article(
    session_factory: sessionmaker[Session], article_id: int, changes: dict[str, bool]
) -> dict[str, Any] | None:
    with session_factory() as session:
        article = session.get(Article, article_id)
        if article is None:
            return None
        for field, value in changes.items():
            setattr(article, field, value)
        if "read" in changes:
            article.read_at = datetime.now(UTC) if changes["read"] else None
        session.commit()
    return get_article(session_factory, article_id)


def cover_url(article: Article) -> str | None:
    for image in sorted(article.images, key=lambda item: item.id):
        if (image.width or 0) >= COVER_MINIMUM[0] and (image.height or 0) >= COVER_MINIMUM[1]:
            return f"/media/{image.id}"
    return None


def formatting_spans(article: Article) -> list[dict[str, Any]]:
    document = render_document(article.html, article.canonical_url)
    if document.text != article.text:
        return []
    return content_spans(document, article)


def content_spans(document: Document, article: Article) -> list[dict[str, Any]]:
    stored = {image.original_url: image.id for image in article.images}
    cover = cover_url(article)
    cover_names = {
        picture_name(image.original_url)
        for image in article.images
        if f"/media/{image.id}" == cover
    }
    spans: list[dict[str, Any]] = []
    for span in document.spans:
        value = asdict(span)
        if span.kind == "image":
            identifier = stored.get(span.href or "")
            repeated = f"/media/{identifier}" == cover or picture_name(span.href) in cover_names
            value["href"] = "" if identifier is None or repeated else f"/media/{identifier}"
        spans.append(value)
        if span.kind == "pre":
            code = document.text[span.start : span.end]
            spans.extend(
                asdict(Span(span.start + start, span.start + end, kind))
                for start, end, kind in highlight(code, span.language)
            )
    return spans


def translation_spans(markup: str, article: Article) -> list[dict[str, Any]]:
    document = render_document(markup)
    if document.text != translation_text(markup):
        return []
    return content_spans(document, article)


def picture_name(address: str | None) -> str:
    name = urlsplit(address or "").path.rsplit("/", 1)[-1]
    return SIZE_SUFFIX.sub("", name)


def tag_names(article: Article, profile: str | None) -> list[str]:
    names = [
        link.tag.name
        for link in article.tag_links
        if profile is None or link.tag.profile == profile
    ]
    return list(dict.fromkeys(names))


def serialize_article(
    article: Article, include_content: bool, profile: str | None = None
) -> dict[str, Any]:
    source: dict[str, Any] | None = None
    if article.source is not None:
        source = {"id": article.source.id, "name": article.source.name}
    payload: dict[str, Any] = {
        "id": article.id,
        "source": source,
        "url": article.canonical_url,
        "title": article.title,
        "author": article.author,
        "language": article.language,
        "summary": article.summary,
        "published_at": article.published_at,
        "collected_at": article.collected_at,
        "score": article.score,
        "read": article.read,
        "read_at": article.read_at,
        "saved": article.saved,
        "tags": tag_names(article, profile),
        "cover": cover_url(article),
        "images": [
            {
                "id": image.id,
                "url": f"/media/{image.id}",
                "media_type": image.media_type,
                "width": image.width,
                "height": image.height,
            }
            for image in article.images
        ],
    }
    if include_content:
        payload["html"] = article.html
        payload["text"] = article.text
        payload["spans"] = formatting_spans(article)
        payload["highlights"] = [serialize_highlight(highlight) for highlight in article.highlights]
        payload["notes"] = [serialize_note(note) for note in article.notes]
        payload["summaries"] = [
            {"id": summary.id, "language": summary.language, "text": summary.text}
            for summary in article.summaries
        ]
        payload["translations"] = [
            {
                "id": translation.id,
                "language": translation.language,
                "provider": translation.provider,
                "model": translation.model,
                "title": translation.title,
                "html": translation.html,
                "text": translation_text(translation.html),
                "spans": translation_spans(translation.html, article),
                "created_at": translation.created_at,
            }
            for translation in article.translations
        ]
    return payload


def serialize_highlight(highlight: Highlight) -> dict[str, Any]:
    return {
        "id": highlight.id,
        "translation_id": highlight.translation_id,
        "start": highlight.start,
        "end": highlight.end,
        "quoted_text": highlight.quoted_text,
        "context": highlight.context,
        "color": highlight.color,
        "detached": highlight.detached,
    }


def serialize_note(note: Note) -> dict[str, Any]:
    return {
        "id": note.id,
        "highlight_id": note.highlight_id,
        "markdown": note.markdown,
        "created_at": note.created_at,
        "updated_at": note.updated_at,
    }
