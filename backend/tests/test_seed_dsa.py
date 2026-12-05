"""Deterministic checks for the curated DSA bank (RULES.md §4)."""

from backend.seed_dsa import PROBLEMS, verify_bank
from backend.services.coding_challenges import _validate_challenge


def test_bank_is_non_empty_and_valid():
    assert len(PROBLEMS) >= 20
    titles = [p["title"] for p in PROBLEMS]
    assert len(titles) == len(set(titles))
    for p in PROBLEMS:
        normalized = _validate_challenge(
            {k: p[k] for k in ("title", "prompt", "function_signature", "starter_code", "test_cases", "expected_time_complexity")},
            p["skill"],
            "python",
        )
        assert normalized is not None, p["title"]
        assert 3 <= len(normalized["test_cases"]) <= 6, p["title"]


def test_first_case_matches_prompt_example():
    for p in PROBLEMS:
        first = p["test_cases"][0]
        assert f"Input:\n{first['stdin']}" in p["prompt"], p["title"]
        assert f"Output:\n{first['expected']}" in p["prompt"], p["title"]


def test_bank_has_studio_metadata():
    slugs = [p["slug"] for p in PROBLEMS]
    assert len(slugs) == len(set(slugs))
    assert all(p["source"] == "curated" for p in PROBLEMS)
    assert [p["problem_number"] for p in PROBLEMS] == list(range(1, len(PROBLEMS) + 1))
    for p in PROBLEMS:
        assert len(p["hints"]) == 3, p["title"]
        assert p["solutions"]["python"].strip(), p["title"]
        assert set(p["starter_templates"]) == {"python", "javascript", "java", "cpp"}, p["title"]
        public = [t for t in p["test_cases"] if not t.get("hidden")]
        hidden = [t for t in p["test_cases"] if t.get("hidden")]
        assert public, f"{p['title']} needs a public sample for Run"
        assert hidden, f"{p['title']} needs at least one hidden case for Submit"


def test_reference_solutions_match_expected_outputs():
    """Every expected output is produced by a real solution (offline subprocess)."""
    failures = verify_bank()
    assert not failures, "\n".join(failures[:10])
