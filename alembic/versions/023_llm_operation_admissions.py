"""add durable LLM operation admissions

Revision ID: 023_llm_operation_admissions
Revises: 022_llm_usage_accounting
Create Date: 2026-12-23

Batch 4C closure (A7/A8): the operation id handed out by quota admission is a
durable row, so usage can only be recorded for a real admitted operation, by its
owner, on the admission's UTC day, once.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "023_llm_operation_admissions"
down_revision: Union[str, None] = "022_llm_usage_accounting"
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


def _has_table(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def _has_index(bind, table: str, name: str) -> bool:
    try:
        return any(i.get("name") == name for i in sa.inspect(bind).get_indexes(table))
    except Exception:
        return False


def upgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    if offline or not _has_table(bind, "llm_operation_admissions"):
        op.create_table(
            "llm_operation_admissions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("purpose", sa.String(length=40), nullable=False),
            sa.Column("usage_date", sa.Date(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
    if offline or not _has_index(bind, "llm_operation_admissions", "ix_llm_operation_admissions_user_id"):
        op.create_index("ix_llm_operation_admissions_user_id", "llm_operation_admissions", ["user_id"])
    if offline or not _has_index(bind, "llm_operation_admissions", "ix_llm_operation_admissions_usage_date"):
        op.create_index("ix_llm_operation_admissions_usage_date", "llm_operation_admissions", ["usage_date"])
    # Provider name for cross-runtime usage rows.
    insp = None if offline else sa.inspect(bind)
    has_provider = False if offline else any(c["name"] == "provider" for c in insp.get_columns("llm_usage_log"))
    if offline or not has_provider:
        with op.batch_alter_table("llm_usage_log") as batch:
            batch.add_column(sa.Column("provider", sa.String(length=40), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    offline = _is_offline(bind)
    insp = None if offline else sa.inspect(bind)
    has_provider = False if offline else any(c["name"] == "provider" for c in insp.get_columns("llm_usage_log"))
    if offline or has_provider:
        with op.batch_alter_table("llm_usage_log") as batch:
            batch.drop_column("provider")
    if offline or _has_index(bind, "llm_operation_admissions", "ix_llm_operation_admissions_usage_date"):
        op.drop_index("ix_llm_operation_admissions_usage_date", table_name="llm_operation_admissions")
    if offline or _has_index(bind, "llm_operation_admissions", "ix_llm_operation_admissions_user_id"):
        op.drop_index("ix_llm_operation_admissions_user_id", table_name="llm_operation_admissions")
    if offline or _has_table(bind, "llm_operation_admissions"):
        op.drop_table("llm_operation_admissions")
