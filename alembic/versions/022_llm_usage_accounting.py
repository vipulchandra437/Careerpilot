"""add usage accounting metadata to llm_usage_log

Revision ID: 022_llm_usage_accounting
Revises: 021_llm_daily_usage_quota
Create Date: 2026-12-23

Batch 4C (RB-06/RB-07): durable operation/attempt identity and explicit
known/unknown usage and cost status. Additive and nullable - historical rows
keep NULL metadata and stay legacy/ambiguous (never reinterpreted as true zero).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "022_llm_usage_accounting"
down_revision: Union[str, None] = "021_llm_daily_usage_quota"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = [
    ("operation_id", sa.String(length=36)),
    ("attempt_index", sa.Integer()),
    ("usage_status", sa.String(length=20)),
    ("cost_status", sa.String(length=20)),
]


def _is_offline(bind) -> bool:
    try:
        from sqlalchemy.engine.mock import MockConnection
        if isinstance(bind, MockConnection):
            return True
    except Exception:
        pass
    return False


def _has_column(bind, table: str, column: str) -> bool:
    insp = sa.inspect(bind)
    return any(c["name"] == column for c in insp.get_columns(table))


def _has_index(bind, table: str, name: str) -> bool:
    insp = sa.inspect(bind)
    try:
        return any(i.get("name") == name for i in insp.get_indexes(table))
    except Exception:
        return False


def _has_unique(bind, table: str, name: str) -> bool:
    insp = sa.inspect(bind)
    try:
        return any(c.get("name") == name for c in insp.get_unique_constraints(table))
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    with op.batch_alter_table("llm_usage_log") as batch:
        for name, type_ in _COLUMNS:
            if offline or not _has_column(bind, "llm_usage_log", name):
                batch.add_column(sa.Column(name, type_, nullable=True))
        if offline or not _has_unique(bind, "llm_usage_log", "uq_llm_usage_operation_attempt"):
            batch.create_unique_constraint("uq_llm_usage_operation_attempt", ["operation_id", "attempt_index"])
    if offline or not _has_index(bind, "llm_usage_log", "ix_llm_usage_log_operation_id"):
        op.create_index("ix_llm_usage_log_operation_id", "llm_usage_log", ["operation_id"])


def downgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    if offline or _has_index(bind, "llm_usage_log", "ix_llm_usage_log_operation_id"):
        op.drop_index("ix_llm_usage_log_operation_id", table_name="llm_usage_log")
    with op.batch_alter_table("llm_usage_log") as batch:
        if offline or _has_unique(bind, "llm_usage_log", "uq_llm_usage_operation_attempt"):
            batch.drop_constraint("uq_llm_usage_operation_attempt", type_="unique")
        for name, _ in _COLUMNS:
            if offline or _has_column(bind, "llm_usage_log", name):
                batch.drop_column(name)
