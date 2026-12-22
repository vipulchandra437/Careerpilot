"""Add explicit profile_data column for manual profile inputs.

DB-003: manual skills/projects/education/experience were merged into resume_data
JSON. This adds an explicit JSON column so manual profile data has a dedicated
schema location while preserving existing resume_data behavior.
"""

from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa

revision: str = "020_profile_data_column"
down_revision: Union[str, None] = "019_dsa_studio_problems"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(bind, table: str, column: str) -> bool:
    return column in {c["name"] for c in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    if context.is_offline_mode():
        op.add_column("profile_snapshots", sa.Column("profile_data", sa.JSON(), nullable=True))
        return
    bind = op.get_bind()
    if not _has_column(bind, "profile_snapshots", "profile_data"):
        op.add_column("profile_snapshots", sa.Column("profile_data", sa.JSON(), nullable=True))


def downgrade() -> None:
    # No-op: fresh databases get this column from 001/create_all.
    return
