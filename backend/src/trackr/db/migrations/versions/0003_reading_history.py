import sqlalchemy as sa
from alembic import op

revision = "0003_reading_history"
down_revision = "0002_ai_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("articles")}
    if "read_at" in columns:
        return
    op.add_column("articles", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_articles_read_at", "articles", ["read_at"])


def downgrade() -> None:
    op.drop_index("ix_articles_read_at", table_name="articles")
    op.drop_column("articles", "read_at")
