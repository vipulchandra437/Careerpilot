"""Add DSA Studio fields and tables.

Extends ``challenges`` with curated-bank metadata (slug, source, hints,
solutions, per-language starters, company tags) and adds bookmarks, per-problem
progress, and the daily-challenge table. ``001_initial`` builds the current
schema from the models, so this revision exists to upgrade databases stamped
before those models changed. Every step is idempotent.
"""

from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa
from sqlalchemy import inspect

revision: str = "017_dsa_studio"
down_revision: Union[str, None] = "016_users_is_active"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = (
    ("slug", sa.String(160), True, None),
    ("source", sa.String(20), False, "generated"),
    ("problem_number", sa.Integer(), True, None),
    ("hints", sa.JSON(), False, "[]"),
    ("solutions", sa.JSON(), False, "{}"),
    ("starter_templates", sa.JSON(), False, "{}"),
    ("companies", sa.JSON(), False, "[]"),
)


def _has_column(bind, table: str, column: str) -> bool:
    return column in {c["name"] for c in inspect(bind).get_columns(table)}


def _has_index(bind, table: str, name: str) -> bool:
    return name in {i["name"] for i in inspect(bind).get_indexes(table)}


def upgrade() -> None:
    if context.is_offline_mode():
        return  # 001 baseline already emits the current schema in offline SQL.

    bind = op.get_bind()
    for name, column_type, nullable, server_default in _COLUMNS:
        if not _has_column(bind, "challenges", name):
            op.add_column(
                "challenges",
                sa.Column(name, column_type, nullable=nullable, server_default=server_default),
            )

    if not _has_index(bind, "challenges", "ix_challenges_slug"):
        op.create_index("ix_challenges_slug", "challenges", ["slug"], unique=True)

    inspector = inspect(bind)
    if not inspector.has_table("bookmarks"):
        op.create_table(
            "bookmarks",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), nullable=False),
            sa.Column("challenge_id", sa.String(36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "challenge_id", name="uq_bookmark_user_challenge"),
        )
        op.create_index("ix_bookmarks_user_id", "bookmarks", ["user_id"])

    if not inspector.has_table("user_problem_progress"):
        op.create_table(
            "user_problem_progress",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("user_id", sa.String(36), nullable=False),
            sa.Column("challenge_id", sa.String(36), nullable=False),
            sa.Column("status", sa.String(20), nullable=False),
            sa.Column("attempts_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("best_runtime_ms", sa.Integer(), nullable=True),
            sa.Column("last_attempted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("solved_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("user_id", "challenge_id", name="uq_progress_user_challenge"),
        )
        op.create_index("ix_user_problem_progress_user_id", "user_problem_progress", ["user_id"])

    if not inspector.has_table("daily_challenges"):
        op.create_table(
            "daily_challenges",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("challenge_date", sa.String(10), nullable=False),
            sa.Column("challenge_id", sa.String(36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "ix_daily_challenges_challenge_date", "daily_challenges", ["challenge_date"], unique=True
        )


def downgrade() -> None:
    # No-op: fresh databases get these from 001/create_all and may rely on the
    # tables, so dropping them would destroy studio data.
    return
