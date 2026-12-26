import unittest
from datetime import UTC, datetime

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from trackr.config.models import AppConfig, ProfileConfig, TagConfig
from trackr.db.models import Article, Base, ProfileSource, Source
from trackr.ranking.scorer import calculate_score, rank_articles


class RankingTests(unittest.TestCase):
    def test_score_caps_each_component_and_applies_tag_matches(self) -> None:
        now = datetime(2026, 12, 24, 12, tzinfo=UTC)
        score, tags = calculate_score(
            "Linux kernel release",
            "Linux kernel release with a major update",
            1.0,
            [TagConfig(name="kernel", keywords=["Linux kernel"])],
            2,
            now,
            now,
        )
        self.assertEqual(score, 80)
        self.assertEqual(tags, ["kernel"])

    def test_ranker_links_tags_and_detects_cross_source_repetition(self) -> None:
        now = datetime(2026, 12, 24, 12, tzinfo=UTC)
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        with factory() as session:
            first_source = Source(name="First", url="https://first.example/feed", weight=1.0)
            second_source = Source(name="Second", url="https://second.example/feed", weight=0.5)
            third_source = Source(name="Third", url="https://third.example/feed", weight=1.0)
            session.add_all([first_source, second_source, third_source])
            session.flush()
            session.add_all(
                ProfileSource(profile="linux", source_id=source.id)
                for source in (first_source, second_source, third_source)
            )
            session.add_all(
                [
                    Article(
                        source_id=first_source.id,
                        canonical_url="https://first.example/story",
                        url_hash="1" * 64,
                        title="Linux kernel receives a major security update",
                        language="en",
                        text="A Linux kernel security update fixes a serious bug.",
                        published_at=now,
                    ),
                    Article(
                        source_id=second_source.id,
                        canonical_url="https://second.example/story",
                        url_hash="2" * 64,
                        title="Linux kernel receives a major security update",
                        language="en",
                        text="The Linux kernel receives a security update.",
                        published_at=now,
                    ),
                    Article(
                        source_id=third_source.id,
                        canonical_url="https://third.example/story",
                        url_hash="3" * 64,
                        title="Linux kernel receives a major security update",
                        language="en",
                        text="The Linux kernel gets an important security update.",
                        published_at=now,
                    ),
                ]
            )
            session.commit()
        tags = [TagConfig(name="kernel", keywords=["linux kernel"])]
        config = AppConfig(profiles=[ProfileConfig(id="linux", name="Linux", tags=tags)])
        self.assertEqual(rank_articles(factory, config, now), 3)
        with factory() as session:
            article = session.scalar(select(Article).where(Article.source_id == 3))
            if article is None:
                self.fail("ranked article was not stored")
            self.assertGreaterEqual(article.score, 70)
            self.assertEqual(article.tag_links[0].tag.name, "kernel")
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
