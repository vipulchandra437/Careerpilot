"""Shared disposable PostgreSQL runtime discovery for tests (portable, no secrets printed).

Environment:
- CAREERPILOT_PG_RUNTIME: runtime root (default Windows temp runtime used locally).
- CAREERPILOT_PSQL: psql executable (default <runtime>/pgsql/bin/psql.exe, else `psql` on PATH).
- CAREERPILOT_PG_HOST / CAREERPILOT_PG_PORT: default 127.0.0.1 / 55432.
- CAREERPILOT_PG_USER: default postgres.
- CAREERPILOT_PG_PASSWORD: default read from <runtime>/pw.txt (never printed).
- CAREERPILOT_REQUIRE_PG=1: fail instead of skip when the runtime is unavailable,
  so required CI cases cannot silently skip.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

DEFAULT_RUNTIME = Path(
    os.environ.get("CAREERPILOT_PG_RUNTIME", r"C:\Users\ranav\AppData\Local\Temp\careerpilot-pg-runtime")
)


def _psql_path(base: Path) -> Path | None:
    configured = os.environ.get("CAREERPILOT_PSQL")
    if configured:
        candidate = Path(configured)
        if candidate.exists():
            return candidate
        found = shutil.which(configured)
        return Path(found) if found else None
    local = base / "pgsql" / "bin" / "psql.exe"
    if local.exists():
        return local
    found = shutil.which("psql")
    return Path(found) if found else None


def pg_runtime():
    base = DEFAULT_RUNTIME
    psql = _psql_path(base)
    if psql is None:
        return None
    host = os.environ.get("CAREERPILOT_PG_HOST", "127.0.0.1")
    port = int(os.environ.get("CAREERPILOT_PG_PORT", "55432"))
    user = os.environ.get("CAREERPILOT_PG_USER", "postgres")
    pw = os.environ.get("CAREERPILOT_PG_PASSWORD")
    if pw is None:
        pwfile = base / "pw.txt"
        if not pwfile.exists():
            return None
        pw = pwfile.read_text(encoding="utf-8").strip()
    env = os.environ.copy()
    env["PGPASSWORD"] = pw
    probe = subprocess.run(
        [str(psql), "-h", host, "-p", str(port), "-U", user, "-d", "postgres", "-c", "select 1"],
        capture_output=True, text=True, env=env,
    )
    if probe.returncode != 0:
        return None
    return {"base": base, "psql": psql, "host": host, "port": port, "user": user, "pw": pw, "env": env}


def pg_unavailable(reason: str = "disposable postgres runtime not available"):
    if os.environ.get("CAREERPILOT_REQUIRE_PG") == "1":
        pytest.fail(f"PostgreSQL runtime required but unavailable: {reason}")
    pytest.skip(reason)
