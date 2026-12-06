"""DSA Studio Problem/Submission tables — schema no-op.

``001_initial`` creates ``problem`` and ``submission`` from ``Base.metadata``,
so this revision only exists to keep the chain linear.
"""

revision = "019_dsa_studio_problems"
down_revision = "018_dsa_studio_models"
branch_labels = None
depends_on = None


def upgrade() -> None:
    return


def downgrade() -> None:
    return
