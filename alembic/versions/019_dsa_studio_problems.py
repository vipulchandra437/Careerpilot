"""M2: DSA Studio — Problem and submission tables (additive only).

This migration adds two new tables:
- `problem` — DSA Practice Studio curated problems
- `submission` — student submissions to DSA problems

The `topic` and `problem_topic` tables already exist from migration 018.
No existing rows are modified or deleted.
"""

import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision = "019_dsa_studio_problems"
down_revision = "018_dsa_studio_models"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ### commands auto generated - adjusted manually ###

    # 1. Create `problem` table for DSA Practice Studio curated bank
    op.create_table(
        "problem",
        sa.Column("id", sa.String(36), primary_key=True, default=lambda: str(uuid.uuid4())),
        sa.Column("slug", sa.String(160), nullable=False, unique=True, index=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("prompt", sa.Text, nullable=False),
        sa.Column("function_signature", sa.Text, nullable=False),
        sa.Column("starter_code", sa.Text, nullable=False, server_default=""),
        sa.Column("language", sa.String(32), nullable=False, server_default="python"),
        sa.Column("test_cases", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("expected_time_complexity", sa.Text, nullable=True),
        sa.Column(
            "difficulty", sa.String(20), nullable=False, server_default="medium", index=True
        ),
        sa.Column(
            "topic_ids", sa.JSON, nullable=False, server_default="[]"
        ),  # fks to topic.id
        sa.Column(
            "source", sa.String(20), nullable=False, server_default="curated", index=True
        ),
        sa.Column(
            "companies", sa.JSON, nullable=False, server_default="[]"
        ),
        sa.Column(
            "hints", sa.JSON, nullable=False, server_default="[]"
        ),  # [concept, approach, algorithm]
        sa.Column(
            "solutions", sa.JSON, nullable=False, server_default="{}"
        ),
        sa.Column(
            "starter_templates", sa.JSON, nullable=False, server_default="{}"
        ),
        sa.Column(
            "accepted_count", sa.Integer, nullable=False, default=0
        ),
        sa.Column(
            "attempts_count", sa.Integer, nullable=False, default=0
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            default=lambda: datetime.now(timezone.utc),
            nullable=False,
        ),
    )

    # 2. Create `submission` table for problem submissions
    op.create_table(
        "submission",
        sa.Column("id", sa.String(36), primary_key=True, default=lambda: str(uuid.uuid4())),
        sa.Column("user_id", sa.String(36), nullable=False, index=True),
        sa.Column("problem_id", sa.String(36), nullable=False, index=True),
        sa.Column("roadmap_milestone_id", sa.String(36), nullable=True, index=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="failed"),
        sa.Column("code_submitted", sa.Text, nullable=False),
        sa.Column("results", sa.JSON, nullable=False, server_default="[]"),
        sa.Column(
            "difficulty_at_submission", sa.String(20), nullable=True
        ),
        sa.Column(
            "consecutive_correct", sa.Integer, nullable=False, default=0
        ),
        sa.Column(
            "consecutive_wrong", sa.Integer, nullable=False, default=0
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            default=lambda: datetime.now(timezone.utc),
            nullable=False,
        ),
    )

    # ### end Alembic commands ###


def downgrade() -> None:
    # ### commands auto generated - adjusted manually ###
    op.drop_table("submission")
    op.drop_table("problem")
    # ### end Alembic commands ###