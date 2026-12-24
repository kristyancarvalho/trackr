from __future__ import annotations

import json
from collections import defaultdict, deque
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.models import AppConfig, TagConfig
from trackr.db.models import Article, ArticleTag, Source, Tag


def calculate_score(
    title: str,
    text: str,
    source_weight: float,
    tags: Sequence[TagConfig],
    peer_titles: int,
    published_at: datetime | None,
    now: datetime,
) -> tuple[int, list[str]]:
    content = f"{title}\n{text}".casefold()
    matching_tags = [
        tag.name
        for tag in tags
        if any(keyword.strip() and keyword.casefold() in content for keyword in tag.keywords)
    ]
    source_score = min(30.0, max(0.0, source_weight * 30.0))
    tag_score = min(30, len(matching_tags) * 10)
    repetition_score = min(25, peer_titles * 12.5)
    article_time = published_at or now
    if article_time.tzinfo is None:
        article_time = article_time.replace(tzinfo=UTC)
    age_hours = max(0.0, (now - article_time.astimezone(UTC)).total_seconds() / 3600)
    recency_score = max(0.0, 15.0 * (1.0 - age_hours / 72.0))
    score = round(source_score + tag_score + repetition_score + recency_score)
    return min(100, max(0, score)), matching_tags


def title_similarity(left: str, right: str) -> float:
    left_words = {word for word in left.casefold().split() if len(word) > 2}
    right_words = {word for word in right.casefold().split() if len(word) > 2}
    if not left_words or not right_words:
        return 0.0
    overlap = len(left_words & right_words) / len(left_words | right_words)
    if overlap < 0.55:
        return overlap
    return max(overlap, SequenceMatcher(None, left.casefold(), right.casefold()).ratio())


def rank_articles(
    session_factory: sessionmaker[Session], config: AppConfig, now: datetime | None = None
) -> int:
    current_time = now or datetime.now(UTC)
    with session_factory() as session:
        article_rows = session.execute(
            select(Article, Source.weight, Source.id)
            .outerjoin(Source, Article.source_id == Source.id)
            .where(Article.collected_at >= current_time - timedelta(days=7))
            .order_by(Article.published_at.desc(), Article.id.asc())
        ).all()
        db_tags: dict[str, Tag] = {}
        for configured_tag in config.tags:
            tag = session.scalar(select(Tag).where(Tag.name == configured_tag.name))
            if tag is None:
                tag = Tag(name=configured_tag.name, keywords=json.dumps(configured_tag.keywords))
                session.add(tag)
                session.flush()
            else:
                tag.keywords = json.dumps(configured_tag.keywords)
            db_tags[configured_tag.name.casefold()] = tag
        peer_titles: dict[str, deque[tuple[int | None, str]]] = defaultdict(deque)
        rows = list(article_rows)
        for article, source_weight, source_id in rows:
            language = article.language.casefold()
            candidates = peer_titles[language]
            similar_sources: set[int] = set()
            for peer_source_id, peer_title in candidates:
                if source_id is None or peer_source_id is None or peer_source_id == source_id:
                    continue
                if title_similarity(article.title, peer_title) >= 0.82:
                    similar_sources.add(peer_source_id)
            score, matching_names = calculate_score(
                article.title,
                article.text,
                source_weight or 0.0,
                config.tags,
                len(similar_sources),
                article.published_at,
                current_time,
            )
            article.score = score
            article.tag_links.clear()
            article.tag_links.extend(
                ArticleTag(tag=db_tags[name.casefold()])
                for name in matching_names
                if name.casefold() in db_tags
            )
            candidates.append((source_id, article.title))
            if len(candidates) > 100:
                candidates.pop()
        session.commit()
        return len(rows)
