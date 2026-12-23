"""add provider attempt outcome to llm_usage_log

Revision ID: 024_llm_attempt_outcome
Revises: 023_llm_operation_admissions
Create Date: 2026-12-23

Batch 4C final: every actually dispatched provider attempt gets a traceable
outcome (success, retryable/non-retryable failure, timeout, cancelled, malformed).
Additive and nullable - historical rows keep NULL.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "024_llm_attempt_outcome"
down_revision: Union[str, None] = "023_llm_operation_admissions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_offline(bind) -> bool:
    try:
        from sqlalchemy.engine.mock import MockConnection
        if isinstance(bind, MockConnection):
            return True
    except Exception:
        pass
    return False


def _has_column(bind, table: str, column: str) -> bool:
    return any(c["name"] == column for c in sa.inspect(bind).get_columns(table))


def upgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    if offline or not _has_column(bind, "llm_usage_log", "outcome"):
        with op.batch_alter_table("llm_usage_log") as batch:
            batch.add_column(sa.Column("outcome", sa.String(length=30), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    if offline or _has_column(bind, "llm_usage_log", "outcome"):
        with op.batch_alter_table("llm_usage_log") as batch:
            batch.drop_column("outcome")
