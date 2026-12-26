from __future__ import annotations

import json
import re
from collections import defaultdict, deque
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from itertools import combinations
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from trackr.config.models import AppConfig, ProfileConfig, TagConfig
from trackr.db.models import AIUsage, Article, ArticleTag, ProfileSource, Source, Tag
from trackr.feeds.canonical import canonicalize_url

LINK_PATTERN = re.compile(r'href="(https?://[^"]+)"')
WORD_EDGE = re.compile(r"[a-z0-9]")
TITLE_MATCH = 0.82
TITLE_WINDOW = 300
MAX_LINK_GROUP = 5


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
        if any(matches_keyword(content, keyword) for keyword in tag.keywords)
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


def matches_keyword(content: str, keyword: str) -> bool:
    needle = keyword.strip().casefold()
    if not needle:
        return False
    start = r"(?<![a-z0-9])" if WORD_EDGE.match(needle[0]) else ""
    end = r"(?![a-z0-9])" if WORD_EDGE.match(needle[-1]) else ""
    return re.search(f"{start}{re.escape(needle)}{end}", content) is not None


def article_links(article: Article) -> set[str]:
    links = {article.canonical_url}
    for value in LINK_PATTERN.findall(article.html or ""):
        try:
            canonical = canonicalize_url(value)
        except ValueError:
            continue
        if urlsplit(canonical).path != "/":
            links.add(canonical)
    return links


def repeated_sources(articles: Sequence[Article]) -> dict[int, set[int]]:
    matches: dict[int, set[int]] = defaultdict(set)
    add_title_matches(articles, matches)
    add_link_matches(articles, matches)
    return matches


def record_match(matches: dict[int, set[int]], first: Article, second: Article) -> None:
    if first.source_id is None or second.source_id is None:
        return
    if first.source_id != second.source_id:
        matches[first.id].add(second.source_id)
        matches[second.id].add(first.source_id)


def add_title_matches(articles: Sequence[Article], matches: dict[int, set[int]]) -> None:
    recent: dict[str, deque[Article]] = defaultdict(lambda: deque(maxlen=TITLE_WINDOW))
    for article in articles:
        candidates = recent[article.language.casefold()]
        for peer in candidates:
            if title_similarity(article.title, peer.title) >= TITLE_MATCH:
                record_match(matches, article, peer)
        candidates.append(article)


def add_link_matches(articles: Sequence[Article], matches: dict[int, set[int]]) -> None:
    by_link: dict[str, list[Article]] = defaultdict(list)
    for article in articles:
        for link in article_links(article):
            by_link[link].append(article)
    for group in by_link.values():
        if len(group) <= MAX_LINK_GROUP:
            for first, second in combinations(group, 2):
                record_match(matches, first, second)


def sync_tags(session: Session, config: AppConfig) -> dict[tuple[str, str], Tag]:
    stored = {(tag.profile, tag.name): tag for tag in session.scalars(select(Tag))}
    tags: dict[tuple[str, str], Tag] = {}
    for profile in config.profiles:
        for item in profile.tags:
            key = (profile.id, item.name)
            tag = stored.get(key)
            if tag is None:
                tag = Tag(profile=profile.id, name=item.name)
                session.add(tag)
            tag.keywords = json.dumps(item.keywords)
            tags[key] = tag
    for key, tag in stored.items():
        if key not in tags:
            session.delete(tag)
    session.flush()
    return tags


def source_profiles(session: Session, config: AppConfig) -> dict[int, list[ProfileConfig]]:
    profiles = {profile.id: profile for profile in config.profiles}
    followed: dict[int, list[ProfileConfig]] = defaultdict(list)
    for row in session.scalars(select(ProfileSource).order_by(ProfileSource.profile)):
        if row.profile in profiles:
            followed[row.source_id].append(profiles[row.profile])
    return followed


def rank_articles(
    session_factory: sessionmaker[Session], config: AppConfig, now: datetime | None = None
) -> int:
    current_time = now or datetime.now(UTC)
    cutoff = current_time - timedelta(days=config.retention.days)
    with session_factory() as session:
        rows = session.execute(
            select(Article, Source.weight)
            .outerjoin(Source, Article.source_id == Source.id)
            .where(Article.collected_at >= cutoff)
            .order_by(Article.published_at.desc(), Article.id.asc())
        ).all()
        repetitions = repeated_sources([article for article, _ in rows])
        tags = sync_tags(session, config)
        followed = source_profiles(session, config)
        reranked = set(
            session.scalars(select(AIUsage.article_id).where(AIUsage.operation == "rerank"))
        )
        for article, source_weight in rows:
            scores: list[int] = []
            matched: list[tuple[str, str]] = []
            profiles: list[ProfileConfig | None] = [*followed.get(article.source_id or 0, [])]
            for profile in profiles or [None]:
                score, names = calculate_score(
                    article.title,
                    article.text,
                    source_weight or 0.0,
                    profile.tags if profile else (),
                    len(repetitions.get(article.id, ())),
                    article.published_at,
                    current_time,
                )
                scores.append(score)
                if profile:
                    matched.extend((profile.id, name) for name in names)
            if article.id not in reranked:
                article.score = max(scores)
            article.tag_links.clear()
            session.flush()
            article.tag_links.extend(ArticleTag(tag=tags[key]) for key in matched)
        session.commit()
        return len(rows)
