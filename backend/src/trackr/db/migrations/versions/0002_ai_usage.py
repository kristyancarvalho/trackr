from alembic import op

revision = "0002_ai_usage"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE TABLE IF NOT EXISTS ai_usage ("
        "id INTEGER NOT NULL PRIMARY KEY, "
        "article_id INTEGER NOT NULL, "
        "operation VARCHAR(40) NOT NULL, "
        "created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_ai_usage_article_id ON ai_usage (article_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_ai_usage_created_at ON ai_usage (created_at)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_ai_usage_created_at")
    op.execute("DROP INDEX IF EXISTS ix_ai_usage_article_id")
    op.execute("DROP TABLE IF EXISTS ai_usage")
