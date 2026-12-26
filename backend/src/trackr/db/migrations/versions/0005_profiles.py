import sqlalchemy as sa
from alembic import op

revision = "0005_profiles"
down_revision = "0004_summaries"
branch_labels = None
depends_on = None


def columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "favorite" in columns("articles"):
        merge_favorites_into_saved()
    if "profile" not in columns("tags"):
        scope_tags_to_profiles()
    if not sa.inspect(op.get_bind()).has_table("profile_sources"):
        create_profile_sources()


def merge_favorites_into_saved() -> None:
    op.execute("UPDATE articles SET saved = 1 WHERE favorite = 1")
    op.execute("DROP INDEX IF EXISTS ix_articles_flags")
    op.execute("ALTER TABLE articles DROP COLUMN favorite")
    op.execute("CREATE INDEX ix_articles_flags ON articles (read, saved)")


def scope_tags_to_profiles() -> None:
    op.execute("PRAGMA foreign_keys=OFF")
    op.create_table(
        "tags_scoped",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("profile", sa.String(40), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("keywords", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
        sa.UniqueConstraint("profile", "name", name="uq_tags_profile_name"),
    )
    op.execute(
        "INSERT INTO tags_scoped (id, profile, name, keywords, created_at) "
        "SELECT id, 'linux', name, keywords, created_at FROM tags"
    )
    op.execute("DROP TABLE tags")
    op.execute("ALTER TABLE tags_scoped RENAME TO tags")


def create_profile_sources() -> None:
    op.create_table(
        "profile_sources",
        sa.Column("profile", sa.String(40), primary_key=True),
        sa.Column(
            "source_id",
            sa.Integer(),
            sa.ForeignKey("sources.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("profile_sources")
    op.add_column(
        "articles", sa.Column("favorite", sa.Boolean(), nullable=False, server_default=sa.false())
    )
