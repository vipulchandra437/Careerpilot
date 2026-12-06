"""DSA Studio models (Topic, ProblemTopic) — schema no-op.

``001_initial`` builds the current schema from ``Base.metadata``, so those
tables already exist on every database that reaches this revision. Kept as a
revision so databases stamped at 017 can still upgrade.
"""

revision = "018_dsa_studio_models"
down_revision = "017_dsa_studio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    return


def downgrade() -> None:
    return
