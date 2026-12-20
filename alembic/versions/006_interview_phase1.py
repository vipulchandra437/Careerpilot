"""Historical interview Phase 1 migration — superseded by the 001 baseline.

Kept only so databases already stamped past this revision can still reach head.
"""

revision = "006_interview_phase1"
down_revision = "005_credit_orders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass