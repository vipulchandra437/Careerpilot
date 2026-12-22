"""Stage 2.1: active DSA schema is Challenge-based; problem.py models are orphaned."""

from pathlib import Path

import backend.models  # noqa: F401
from backend.database import Base


def test_active_dsa_tables_registered_in_metadata():
    tables = set(Base.metadata.tables)
    for required in ["challenges", "challenge_attempts", "challenge_progress", "user_problem_progress", "bookmarks", "daily_challenges"]:
        assert required in tables


def test_orphan_problem_models_not_registered():
    tables = set(Base.metadata.tables)
    for orphan in ["problem", "topic", "problem_topic", "submission"]:
        assert orphan not in tables


def test_dsa_service_uses_challenge_model():
    src = Path("backend/services/dsa.py").read_text(encoding="utf-8")
    assert "from backend.models.challenge import Challenge, UserProblemProgress" in src
    assert "backend.models.problem" not in src
