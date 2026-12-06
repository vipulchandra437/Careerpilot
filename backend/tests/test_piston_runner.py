"""Piston opt-in runner: v2 response parsing and clean failure mapping."""

import httpx
import pytest

from backend.sandbox import executor
from backend.sandbox.executor import SandboxRunError, _run_code_piston


class _Response:
    status_code = 200
    text = ""

    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class _Client:
    def __init__(self, data=None, exc=None):
        self._data = data
        self._exc = exc

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, *args, **kwargs):
        if self._exc:
            raise self._exc
        return _Response(self._data)


def test_piston_parses_v2_run_and_grades(monkeypatch):
    monkeypatch.setattr(
        executor.httpx,
        "Client",
        lambda timeout: _Client({"run": {"stdout": "9\n", "stderr": "", "code": 0}}),
    )
    result = _run_code_piston("python", "print(9)", [{"name": "c", "stdin": "", "expected": "9"}])
    assert result.all_passed


def test_piston_connection_failure_is_sandbox_error(monkeypatch):
    monkeypatch.setattr(
        executor.httpx,
        "Client",
        lambda timeout: _Client(exc=httpx.ConnectError("unreachable")),
    )
    with pytest.raises(SandboxRunError):
        _run_code_piston("python", "print(9)", [{"name": "c", "stdin": "", "expected": "9"}])
