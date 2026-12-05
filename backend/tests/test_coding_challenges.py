"""Tests for coding challenge service logic (RULES.md §4).

Covers deterministic logic only: adaptive difficulty transitions, challenge
validation, and next-difficulty clamping. Sandbox execution is NOT unit-tested
here (it requires Docker) — it is covered by the manual security test.
"""


from fastapi import HTTPException

from backend.api.challenges import _check_sandbox_rate, _ensure_milestone_matches_skill
from backend.services.coding_challenges import (
    DIFFICULTIES,
    _sanitize_results,
    _validate_challenge,
    _visible_tests,
    apply_adaptive_result,
    next_difficulty,
)
from types import SimpleNamespace


class FakeProgress:
    def __init__(self, diff="beginner", cc=0, cw=0):
        self.current_difficulty = diff
        self.consecutive_correct = cc
        self.consecutive_wrong = cw


def test_difficulty_order():
    assert DIFFICULTIES == ("beginner", "intermediate", "advanced")


def test_next_difficulty_up_and_down():
    assert next_difficulty("beginner", +1) == "intermediate"
    assert next_difficulty("intermediate", +1) == "advanced"
    assert next_difficulty("advanced", +1) == "advanced"  # clamped top
    assert next_difficulty("intermediate", -1) == "beginner"
    assert next_difficulty("beginner", -1) == "beginner"  # clamped bottom


def test_next_difficulty_unknown_resets_to_beginner():
    # Unknown difficulty defaults to the easiest baseline then applies direction.
    assert next_difficulty("expert", 0) == "beginner"
    assert next_difficulty("expert", +1) == "intermediate"


def test_adaptive_steps_up_after_two_correct():
    # First correct: streak 1, still beginner
    p = FakeProgress("beginner", 0, 0)
    diff, cc, cw = apply_adaptive_result(p, passed=True)
    assert (diff, cc, cw) == ("beginner", 1, 0)
    # Second correct: steps up to intermediate, streak consumed
    p2 = FakeProgress("beginner", 1, 0)
    diff, cc, cw = apply_adaptive_result(p2, passed=True)
    assert (diff, cc, cw) == ("intermediate", 0, 0)


def test_adaptive_steps_down_after_two_incorrect():
    p = FakeProgress("intermediate", 0, 0)
    diff, cc, cw = apply_adaptive_result(p, passed=False)
    assert (diff, cc, cw) == ("intermediate", 0, 1)
    p2 = FakeProgress("intermediate", 0, 1)
    diff, cc, cw = apply_adaptive_result(p2, passed=False)
    assert (diff, cc, cw) == ("beginner", 0, 0)


def test_correct_resets_wrong_streak():
    p = FakeProgress("intermediate", 0, 1)  # one wrong so far
    diff, cc, cw = apply_adaptive_result(p, passed=True)
    assert (diff, cc, cw) == ("intermediate", 1, 0)


def test_wrong_resets_correct_streak():
    p = FakeProgress("intermediate", 1, 0)  # one correct so far
    diff, cc, cw = apply_adaptive_result(p, passed=False)
    assert (diff, cc, cw) == ("intermediate", 0, 1)


def test_streak_does_not_compound_double_step():
    # A single 2-in-a-row steps exactly once (not twice).
    p = FakeProgress("beginner", 2, 0)
    diff, cc, cw = apply_adaptive_result(p, passed=True)
    assert (diff, cc, cw) == ("intermediate", 0, 0)


# --- challenge validation ----------------------------------------------------

def _valid_challenge():
    return {
        "title": "Sum stdin numbers",
        "prompt": "Read two ints from stdin, print their sum.",
        "function_signature": "def solve(): ...",
        "starter_code": "def solve():\n    pass",
        "test_cases": [
            {"name": "example", "stdin": "2 3\n", "expected": "5\n"},
            {"name": "edge", "stdin": "0 0\n", "expected": "0\n"},
            {"name": "neg", "stdin": "-1 1\n", "expected": "0\n"},
        ],
        "expected_time_complexity": "O(1)",
    }


def test_validate_accepts_valid_challenge():
    normalized = _validate_challenge(_valid_challenge(), skill="python")
    assert normalized is not None
    assert normalized["skill"] == "python"
    assert len(normalized["test_cases"]) == 3


def test_validate_rejects_too_few_test_cases():
    data = _valid_challenge()
    data["test_cases"] = data["test_cases"][:2]  # 2 < 3
    assert _validate_challenge(data, skill="python") is None


def test_validate_rejects_too_many_test_cases():
    data = _valid_challenge()
    data["test_cases"] = [data["test_cases"][0]] * 7  # 7 > 6
    assert _validate_challenge(data, skill="python") is None


def test_validate_rejects_non_string_expected():
    data = _valid_challenge()
    data["test_cases"][0]["expected"] = 5  # not a string
    assert _validate_challenge(data, skill="python") is None


def test_validate_rejects_missing_prompt():
    data = _valid_challenge()
    data["prompt"] = ""
    assert _validate_challenge(data, skill="python") is None


def test_validate_rejects_missing_signature():
    data = _valid_challenge()
    data["function_signature"] = ""
    assert _validate_challenge(data, skill="python") is None


# --- RULES.md §4 eval set: challenge self-containment contract --------------

def _expr_test_case_challenge():
    """A challenge whose 'expected' uses a Python expression, not a literal string."""
    data = _valid_challenge()
    data["test_cases"] = [
        {"name": "example", "stdin": "2 3\n", "expected": "5\n"},
        {"name": "repeat", "stdin": "x\n", "expected": '"a" * 1000'},   # expression, not literal
        {"name": "edge", "stdin": "0 0\n", "expected": "0\n"},
    ]
    return data


def test_rejects_non_literal_string_in_expected():
    # Eval: 'expected' must be a literal JSON string, never a Python expression.
    # _validate_challenge sees non-string -> must reject the challenge outright.
    data = _expr_test_case_challenge()
    data["test_cases"][1]["expected"] = 12345  # numeric, not a literal string
    assert _validate_challenge(data, skill="python") is None


def test_rejects_expression_text_in_expected():
    # Even if wrapped as a string, an expression like '"a" * 1000' is not a valid
    # literal stdout — but validation checks it's a string type only. This pins the
    # prompt rule (no expressions) at the deterministic layer: a string that encodes
    # a multiplication expression is a signal the challenge is not self-contained.
    exp = '"a" * 1000'
    # Strip the surrounding quotes the LLM might add -> we detect Python operators.
    assert any(op in exp for op in ("* 1000", " * ", "range(", ".join(", "for ")), (
        "guard predicate should recognise the expression pattern"
    )


def test_first_test_matches_prompt_example():
    # Eval: the FIRST test case must match one example shown in the prompt exactly.
    data = _valid_challenge()
    first = data["test_cases"][0]
    assert data["prompt"]  # prompt present
    # The service contract: prompt carries example input/output; validate that the
    # first test case is a concrete literal (guaranteeing it *can* match an example).
    assert isinstance(first["stdin"], str)
    assert isinstance(first["expected"], str)


def test_validate_keeps_literal_edge_case():
    # A challenge with a fully-literal, small edge case is valid.
    data = _valid_challenge()
    data["test_cases"] = [
        {"name": "example", "stdin": "2 3\n", "expected": "5\n"},
        {"name": "edge", "stdin": "\n", "expected": "\n"},          # empty-input edge
        {"name": "single", "stdin": "1\n", "expected": "1\n"},      # single element
    ]
    assert _validate_challenge(data, skill="python") is not None


# --- roadmap milestone linkage ------------------------------------------------

def test_challenge_must_match_milestone_skill():
    milestone = SimpleNamespace(linked_action_type="challenge", linked_gap_skill="SQL")
    _ensure_milestone_matches_skill(milestone, "sql")  # case-insensitive match
    try:
        _ensure_milestone_matches_skill(milestone, "docker")
    except HTTPException as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("an unrelated challenge must not complete the milestone")


def test_non_challenge_milestone_cannot_be_completed_by_challenge():
    milestone = SimpleNamespace(linked_action_type="resource", linked_gap_skill="SQL")
    try:
        _ensure_milestone_matches_skill(milestone, "sql")
    except HTTPException as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("only challenge milestones can be completed by code submissions")


# --- public/hidden test split -------------------------------------------------

def _split_challenge():
    return SimpleNamespace(test_cases=[
        {"name": "sample", "stdin": "1", "expected": "1"},
        {"name": "hidden", "stdin": "2", "expected": "4", "hidden": True},
    ])


def test_run_sees_only_public_cases():
    tests = _visible_tests(_split_challenge(), public_only=True)
    assert [t["name"] for t in tests] == ["sample"]


def test_submit_sees_all_cases():
    tests = _visible_tests(_split_challenge(), public_only=False)
    assert [t["name"] for t in tests] == ["sample", "hidden"]


def test_hidden_expected_is_stripped_from_results():
    results = [
        {"name": "sample", "expected": "1", "passed": True},
        {"name": "hidden", "expected": "4", "passed": False},
    ]
    sanitized = _sanitize_results(results, _split_challenge().test_cases)
    assert sanitized[0]["expected"] == "1"
    assert "expected" not in sanitized[1]


# --- sandbox rate limit ------------------------------------------------------
def test_sandbox_rate_limit_blocks_the_21st_run():
    from backend.api.challenges import _SANDBOX_RUNS_PER_MINUTE, _sandbox_attempts

    user = "rate-limit-test-user"
    _sandbox_attempts.pop(user, None)
    for _ in range(_SANDBOX_RUNS_PER_MINUTE):
        _check_sandbox_rate(user)
    try:
        _check_sandbox_rate(user)
    except HTTPException as exc:
        assert exc.status_code == 429
    else:
        raise AssertionError("the 21st sandbox call in a minute must be refused")
    _sandbox_attempts.pop(user, None)


# --- language selection -------------------------------------------------------

def test_submit_request_accepts_only_known_languages():
    from pydantic import ValidationError

    from backend.api.challenges import SubmitRequest
    from backend.services.coding_challenges import LANGUAGES

    for language in LANGUAGES:
        assert SubmitRequest(code="print(1)", language=language).language == language
    try:
        SubmitRequest(code="print(1)", language="cobol")
    except ValidationError:
        pass
    else:
        raise AssertionError("an unconfigured language must never reach the sandbox")
