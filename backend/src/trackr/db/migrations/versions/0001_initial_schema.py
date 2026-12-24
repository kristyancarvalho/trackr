from alembic import op

from trackr.db.models import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())
    op.execute(
        "CREATE VIRTUAL TABLE article_fts USING fts5("
        "title, summary, text, content='articles', content_rowid='id')"
    )
    op.execute(
        "CREATE TRIGGER article_fts_insert AFTER INSERT ON articles "
        "BEGIN INSERT INTO article_fts(rowid, title, summary, text) "
        "VALUES (new.id, new.title, new.summary, new.text); END"
    )
    op.execute(
        "CREATE TRIGGER article_fts_delete AFTER DELETE ON articles "
        "BEGIN INSERT INTO article_fts(article_fts, rowid, title, summary, text) "
        "VALUES ('delete', old.id, old.title, old.summary, old.text); END"
    )
    op.execute(
        "CREATE TRIGGER article_fts_update AFTER UPDATE OF title, summary, text ON articles "
        "BEGIN INSERT INTO article_fts(article_fts, rowid, title, summary, text) "
        "VALUES ('delete', old.id, old.title, old.summary, old.text); "
        "INSERT INTO article_fts(rowid, title, summary, text) "
        "VALUES (new.id, new.title, new.summary, new.text); END"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS article_fts_update")
    op.execute("DROP TRIGGER IF EXISTS article_fts_delete")
    op.execute("DROP TRIGGER IF EXISTS article_fts_insert")
    op.execute("DROP TABLE IF EXISTS article_fts")
    Base.metadata.drop_all(bind=op.get_bind())
