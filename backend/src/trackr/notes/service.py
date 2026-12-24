from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import trafilatura
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from trackr.db.models import Article, Highlight, Note, Translation
from trackr.feeds.parser import sanitize_text


class AnnotationError(ValueError):
    pass


def list_notes(session_factory: sessionmaker[Session]) -> list[dict[str, Any]]:
    statement = (
        select(Note)
        .options(selectinload(Note.article))
        .order_by(Note.updated_at.desc(), Note.id.desc())
    )
    with session_factory() as session:
        return [serialize_note(note) for note in session.scalars(statement).all()]


def create_highlight(
    session_factory: sessionmaker[Session], article_id: int, value: dict[str, Any]
) -> dict[str, Any]:
    with session_factory() as session:
        article = session.get(Article, article_id)
        if article is None:
            raise LookupError("article not found")
        translation = None
        translation_id = value.get("translation_id")
        if translation_id is not None:
            translation = session.get(Translation, translation_id)
            if translation is None or translation.article_id != article_id:
                raise LookupError("translation not found for article")
            content = sanitize_text(
                trafilatura.extract(translation.html, output_format="txt") or translation.html
            )
        else:
            content = article.text
        start, end, detached = anchor(
            content, value["start"], value["end"], value["quoted_text"], allow_detached=False
        )
        context = value.get("context") or context_around(content, start, end)
        highlight = Highlight(
            article_id=article_id,
            translation_id=translation_id,
            start=start,
            end=end,
            quoted_text=value["quoted_text"],
            context=context,
            color=value.get("color", "yellow"),
            detached=detached,
        )
        session.add(highlight)
        session.commit()
        session.refresh(highlight)
        return serialize_highlight(highlight)


def update_highlight(
    session_factory: sessionmaker[Session], highlight_id: int, changes: dict[str, Any]
) -> dict[str, Any] | None:
    with session_factory() as session:
        highlight = session.get(Highlight, highlight_id)
        if highlight is None:
            return None
        article = session.get(Article, highlight.article_id)
        if article is None:
            return None
        content = article.text
        if highlight.translation_id is not None:
            translation = session.get(Translation, highlight.translation_id)
            if translation is not None:
                content = sanitize_text(
                    trafilatura.extract(translation.html, output_format="txt") or translation.html
                )
        start = changes.get("start", highlight.start)
        quoted_text = changes.get("quoted_text", highlight.quoted_text)
        end = changes.get("end", start + len(quoted_text))
        if "quoted_text" in changes or "start" in changes or "end" in changes:
            start, end, highlight.detached = anchor(
                content, start, end, quoted_text, allow_detached=True
            )
            highlight.quoted_text = quoted_text
            highlight.start = start
            highlight.end = end
        if "context" in changes:
            highlight.context = changes["context"]
        if "color" in changes:
            highlight.color = changes["color"]
        session.commit()
        session.refresh(highlight)
        return serialize_highlight(highlight)


def delete_highlight(session_factory: sessionmaker[Session], highlight_id: int) -> bool:
    with session_factory() as session:
        highlight = session.get(Highlight, highlight_id)
        if highlight is None:
            return False
        session.delete(highlight)
        session.commit()
        return True


def create_note(
    session_factory: sessionmaker[Session], article_id: int, value: dict[str, Any]
) -> dict[str, Any]:
    with session_factory() as session:
        if session.get(Article, article_id) is None:
            raise LookupError("article not found")
        highlight_id = value.get("highlight_id")
        if highlight_id is not None:
            highlight = session.get(Highlight, highlight_id)
            if highlight is None or highlight.article_id != article_id:
                raise LookupError("highlight not found for article")
        note = Note(article_id=article_id, highlight_id=highlight_id, markdown=value["markdown"])
        session.add(note)
        session.commit()
        session.refresh(note)
        return serialize_note(note)


def update_note(
    session_factory: sessionmaker[Session], note_id: int, changes: dict[str, Any]
) -> dict[str, Any] | None:
    with session_factory() as session:
        note = session.get(Note, note_id)
        if note is None:
            return None
        if "markdown" in changes:
            note.markdown = changes["markdown"]
        if "highlight_id" in changes:
            highlight_id = changes["highlight_id"]
            if highlight_id is not None:
                highlight = session.get(Highlight, highlight_id)
                if highlight is None or highlight.article_id != note.article_id:
                    raise LookupError("highlight not found for article")
            note.highlight_id = highlight_id
        note.updated_at = datetime.now(UTC)
        session.commit()
        session.refresh(note)
        return serialize_note(note)


def delete_note(session_factory: sessionmaker[Session], note_id: int) -> bool:
    with session_factory() as session:
        note = session.get(Note, note_id)
        if note is None:
            return False
        session.delete(note)
        session.commit()
        return True


def anchor(
    content: str, start: int, end: int, quoted_text: str, allow_detached: bool
) -> tuple[int, int, bool]:
    if 0 <= start <= end <= len(content) and content[start:end] == quoted_text:
        return start, end, False
    match_position = content.find(quoted_text)
    if match_position >= 0:
        return match_position, match_position + len(quoted_text), False
    if allow_detached:
        return start, end, True
    raise AnnotationError("quoted text does not match the selected article text")


def context_around(content: str, start: int, end: int) -> str:
    return content[max(0, start - 80) : min(len(content), end + 80)]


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
        "article_id": note.article_id,
        "highlight_id": note.highlight_id,
        "markdown": note.markdown,
        "created_at": note.created_at,
        "updated_at": note.updated_at,
    }
