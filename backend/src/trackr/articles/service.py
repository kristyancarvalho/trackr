from __future__ import annotations

import re
from typing import Any

from sqlalchemy import column, select, table, text
from sqlalchemy.orm import Session, selectinload, sessionmaker

from trackr.db.models import Article, ArticleTag, Highlight, Note, Tag


def list_articles(
    session_factory: sessionmaker[Session],
    query: str | None,
    tag: str | None,
    source_id: int | None,
    language: str | None,
    saved: bool | None,
    favorite: bool | None,
    unread: bool | None,
    annotated: bool | None,
    min_score: int | None,
    cursor: int | None,
    limit: int,
) -> dict[str, Any]:
    statement = select(Article).options(
        selectinload(Article.source),
        selectinload(Article.tag_links).selectinload(ArticleTag.tag),
        selectinload(Article.images),
    )
    if query:
        tokens = re.findall(r"[\w-]+", query, flags=re.UNICODE)
        if tokens:
            fts_query = " AND ".join(f'"{token}"' for token in tokens)
            fts = table("article_fts", column("rowid"))
            matching_ids = (
                select(fts.c.rowid)
                .where(text("article_fts MATCH :fts_query"))
                .params(fts_query=fts_query)
            )
            statement = statement.where(Article.id.in_(matching_ids))
    if tag:
        statement = statement.where(Article.tag_links.any(ArticleTag.tag.has(Tag.name == tag)))
    if source_id is not None:
        statement = statement.where(Article.source_id == source_id)
    if language:
        statement = statement.where(Article.language == language)
    if saved is not None:
        statement = statement.where(Article.saved.is_(saved))
    if favorite is not None:
        statement = statement.where(Article.favorite.is_(favorite))
    if unread is not None:
        statement = statement.where(Article.read.is_(not unread))
    if annotated:
        statement = statement.where(Article.highlights.any() | Article.notes.any())
    if min_score is not None:
        statement = statement.where(Article.score >= min_score)
    if cursor is not None:
        statement = statement.where(Article.id < cursor)
    statement = statement.order_by(Article.id.desc()).limit(limit + 1)
    with session_factory() as session:
        articles = session.scalars(statement).unique().all()
        has_more = len(articles) > limit
        items = articles[:limit]
        next_cursor = str(items[-1].id) if has_more and items else None
        return {
            "items": [serialize_article(article, include_content=False) for article in items],
            "next_cursor": next_cursor,
        }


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
        session.commit()
    return get_article(session_factory, article_id)


def serialize_article(article: Article, include_content: bool) -> dict[str, Any]:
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
        "saved": article.saved,
        "favorite": article.favorite,
        "tags": [link.tag.name for link in article.tag_links],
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
        payload["highlights"] = [serialize_highlight(highlight) for highlight in article.highlights]
        payload["notes"] = [serialize_note(note) for note in article.notes]
        payload["translations"] = [
            {
                "id": translation.id,
                "language": translation.language,
                "provider": translation.provider,
                "model": translation.model,
                "title": translation.title,
                "html": translation.html,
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
