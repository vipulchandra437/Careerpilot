"""Cross-runtime auth interoperability (FastAPI PyJWT <-> Next.js jose)."""
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import jwt as pyjwt
import pytest

from backend.auth import (
    create_access_token,
    create_github_oauth_state,
    create_refresh_token,
    decode_github_oauth_state,
)
from backend.config import get_settings


def _node_verify(token: str, secret: str) -> dict:
    # Uses frontend's installed jose package to verify exactly like Next.js route.
    frontend = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))
    node = shutil.which("node")
    if not node:
        pytest.skip("node is required for cross-runtime jose verification")
    if not os.path.exists(os.path.join(frontend, "node_modules", "jose")):
        pytest.skip("frontend node_modules/jose not installed; cross-runtime verification unavailable")
    script = r"""
import { jwtVerify } from 'jose';
const token = process.argv[1];
const secret = process.argv[2];
try {
  const { payload } = await jwtVerify(token, new TextEncoder().encode(secret), { algorithms: ['HS256'] });
  console.log(JSON.stringify({ok:true, payload}));
} catch (e) {
  console.log(JSON.stringify({ok:false, error: String(e && e.message || e)}));
}
""".strip()
    r = subprocess.run(
        [node, "--input-type=module", "-e", script, token, secret],
        cwd=frontend,
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    line = [ln for ln in r.stdout.splitlines() if ln.strip()][-1]
    return json.loads(line)


def test_fastapi_access_token_accepted_by_nextjs_jose():
    s = get_settings()
    token = create_access_token("user-123", "student", token_version=7)
    out = _node_verify(token, s.jwt_secret_key)
    assert out["ok"] is True
    p = out["payload"]
    assert p["sub"] == "user-123"
    assert p["role"] == "student"
    assert p["type"] == "access"
    assert p["ver"] == 7


def test_fastapi_refresh_token_accepted_by_nextjs_jose():
    s = get_settings()
    token = create_refresh_token("user-456", token_version=2)
    out = _node_verify(token, s.jwt_secret_key)
    assert out["ok"] is True
    assert out["payload"]["type"] == "refresh"
    assert out["payload"]["sub"] == "user-456"


def test_nextjs_rejects_expired_fastapi_token():
    s = get_settings()
    payload = {
        "sub": "u1",
        "role": "student",
        "type": "access",
        "ver": 0,
        "exp": datetime.now(timezone.utc) - timedelta(minutes=5),
    }
    token = pyjwt.encode(payload, s.jwt_secret_key, algorithm=s.jwt_algorithm)
    out = _node_verify(token, s.jwt_secret_key)
    assert out["ok"] is False


def test_nextjs_rejects_wrong_secret():
    get_settings()
    token = create_access_token("user-123", "student")
    out = _node_verify(token, "wrong-secret")
    assert out["ok"] is False


def test_nextjs_rejects_invalid_token():
    s = get_settings()
    out = _node_verify("not-a-token", s.jwt_secret_key)
    assert out["ok"] is False


def test_backend_rejects_wrong_type_for_github_state():
    access = create_access_token("user-1", "student")
    assert decode_github_oauth_state(access, "user-1") is None


def test_github_oauth_state_round_trip():
    token = create_github_oauth_state("user-99")
    nonce = decode_github_oauth_state(token, "user-99")
    assert isinstance(nonce, str) and len(nonce) > 10
    assert decode_github_oauth_state(token, "other") is None
