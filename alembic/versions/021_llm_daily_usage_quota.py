"""add llm_daily_usage quota counter

Revision ID: 021_llm_daily_usage_quota
Revises: 020_profile_data_column
Create Date: 2026-12-22

Atomic per-user daily LLM quota admission counter (RB-04). Preserves existing
LLMUsageLog rows; seeds counters from existing log rows so current-day usage
is not lost when migrating.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "021_llm_daily_usage_quota"
down_revision: Union[str, None] = "020_profile_data_column"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_offline(bind) -> bool:
    # Offline SQL generation uses a mock connection that cannot be inspected.
    try:
        from sqlalchemy.engine.mock import MockConnection
        if isinstance(bind, MockConnection):
            return True
    except Exception:
        pass
    return False


def _has_table(bind, name: str) -> bool:
    if _is_offline(bind):
        return False
    insp = sa.inspect(bind)
    return insp.has_table(name)


def _has_index(bind, table: str, name: str) -> bool:
    if _is_offline(bind):
        return False
    insp = sa.inspect(bind)
    try:
        indexes = insp.get_indexes(table)
    except Exception:
        return False
    return any(i.get("name") == name for i in indexes)


def upgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    if offline or not _has_table(bind, "llm_daily_usage"):
        op.create_table(
            "llm_daily_usage",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("usage_date", sa.Date(), nullable=False),
            sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "usage_date", name="uq_llm_daily_usage_user_date"),
        )
    if offline or not _has_index(bind, "llm_daily_usage", "ix_llm_daily_usage_user_id"):
        op.create_index("ix_llm_daily_usage_user_id", "llm_daily_usage", ["user_id"])
    if offline or not _has_index(bind, "llm_daily_usage", "ix_llm_daily_usage_usage_date"):
        op.create_index("ix_llm_daily_usage_usage_date", "llm_daily_usage", ["usage_date"])

    # Seed from existing usage logs (all days) so current-day quota is preserved.
    # Deterministic IDs avoid requiring extensions.
    dialect = bind.dialect.name
    if dialect == "postgresql":
        bind.execute(sa.text("""
            INSERT INTO llm_daily_usage (id, user_id, usage_date, request_count, updated_at)
            SELECT md5(user_id || ':' || usage_day::text), CAST(user_id AS varchar), usage_day::date, cnt, NOW()
            FROM (
                SELECT user_id, date(timezone('UTC', created_at)) AS usage_day, COUNT(*) AS cnt
                FROM llm_usage_log
                GROUP BY user_id, date(timezone('UTC', created_at))
            ) s
            ON CONFLICT (user_id, usage_date) DO NOTHING
        """))
    else:
        # SQLite / other: date(created_at) yields UTC date for ISO timestamps stored by app.
        bind.execute(sa.text("""
            INSERT OR IGNORE INTO llm_daily_usage (id, user_id, usage_date, request_count, updated_at)
            SELECT lower(hex(randomblob(16))), user_id, date(created_at), COUNT(*), CURRENT_TIMESTAMP
            FROM llm_usage_log
            GROUP BY user_id, date(created_at)
        """))


def downgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    if offline or _has_index(bind, "llm_daily_usage", "ix_llm_daily_usage_usage_date"):
        op.drop_index("ix_llm_daily_usage_usage_date", table_name="llm_daily_usage")
    if offline or _has_index(bind, "llm_daily_usage", "ix_llm_daily_usage_user_id"):
        op.drop_index("ix_llm_daily_usage_user_id", table_name="llm_daily_usage")
    if offline or _has_table(bind, "llm_daily_usage"):
        op.drop_table("llm_daily_usage")
