"""Batch 4B/4B-2: real PostgreSQL quota concurrency Q01-Q20 (RB-05). Runs only when disposable PG runtime is available."""
import asyncio
import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import Date, bindparam, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.ai.orchestrator import Orchestrator
from backend.database import Base
from backend.models.llm_usage import LLMUsageLog
from backend.models.user import User  # noqa: F401


def _pg_runtime():
    base = Path(os.environ.get('CAREERPILOT_PG_RUNTIME', r'C:\Users\ranav\AppData\Local\Temp\careerpilot-pg-runtime'))
    psql = base / 'pgsql' / 'bin' / 'psql.exe'
    pwfile = base / 'pw.txt'
    if not psql.exists() or not pwfile.exists():
        return None
    pw = pwfile.read_text(encoding='utf-8').strip()
    port = int(os.environ.get('CAREERPILOT_PG_PORT', '55432'))
    env = os.environ.copy()
    env['PGPASSWORD'] = pw
    probe = subprocess.run([str(psql), '-h', '127.0.0.1', '-p', str(port), '-U', 'postgres', '-d', 'postgres', '-c', 'select 1'], capture_output=True, text=True, env=env)
    if probe.returncode != 0:
        return None
    return {'base': base, 'psql': psql, 'pw': pw, 'port': port, 'env': env}


def _resp(content="ok"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))], usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1))

class _FakeCompletions:
    def __init__(self, effects=None, delay=0):
        self.effects = list(effects or [])
        self.delay = delay
        self.calls = 0
    async def create(self, **kwargs):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.effects:
            e = self.effects.pop(0)
            if isinstance(e, Exception):
                raise e
            return e
        return _resp()

def _fake_client(effects=None, delay=0):
    comp = _FakeCompletions(effects=effects, delay=delay)
    return SimpleNamespace(chat=SimpleNamespace(completions=comp)), comp

def _settings(st, **over):
    st.llm_daily_call_limit = 5
    st.openrouter_api_key = "test"
    st.llm_pricing = {"openai/gpt-4o-mini": {"input_per_1m": 0.15, "output_per_1m": 0.60}}
    st.openrouter_site_url = "http://localhost"
    st.openrouter_app_name = "test"
    st.llm_connect_timeout_s = 5.0
    st.llm_request_timeout_s = 20.0
    st.llm_total_budget_s = 35.0
    st.llm_max_provider_attempts = 1
    st.llm_retry_after_max_s = 60.0
    for k, v in over.items():
        setattr(st, k, v)

async def _make_user(session, email=None):
    uid = str(uuid.uuid4())
    session.add(User(id=uid, email=email or f"q-{uid[:8]}@example.com", password_hash="x"))
    await session.commit()
    return uid

async def _seed_usage(session, user_id, n, day=None):
    day = day or datetime.now(timezone.utc)
    for _ in range(n):
        session.add(LLMUsageLog(user_id=user_id, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0, created_at=day))
    await session.commit()

async def _count_quota(session, user_id, usage_date):
    day = usage_date.date() if isinstance(usage_date, datetime) else usage_date
    # Typed Date bind: asyncpg rejects plain strings for date parameters.
    stmt = text("SELECT request_count FROM llm_daily_usage WHERE user_id=:uid AND usage_date=:d").bindparams(bindparam("d", type_=Date()))
    r = await session.execute(stmt, {"uid": user_id, "d": day})
    row = r.scalar_one_or_none()
    return int(row) if row is not None else 0


@pytest_asyncio.fixture
async def pg_env():
    rt = _pg_runtime()
    if not rt:
        pytest.skip("disposable postgres runtime not available")
    dbname = f"cp_q_{uuid.uuid4().hex[:10]}"
    subprocess.check_call([str(rt['psql']), '-h', '127.0.0.1', '-p', str(rt['port']), '-U', 'postgres', '-d', 'postgres', '-c', f'create database {dbname}'], env=rt['env'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"postgresql+asyncpg://postgres:{rt['pw']}@127.0.0.1:{rt['port']}/{dbname}"
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    yield {'maker': maker, 'engine': engine, 'url': url, 'rt': rt, 'dbname': dbname}
    await engine.dispose()
    # best-effort drop
    subprocess.run([str(rt['psql']), '-h', '127.0.0.1', '-p', str(rt['port']), '-U', 'postgres', '-d', 'postgres', '-c', f'drop database if exists {dbname} with (force)'], env=rt['env'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


@pytest.mark.asyncio
async def test_PG_Q04_one_remaining_slot_10_concurrent(pg_env):
    maker = pg_env['maker']
    async with maker() as s:
        uid = await _make_user(s)
        await _seed_usage(s, uid, 4)
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.02)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(10)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 1
    assert len(rejected) == 9
    assert comp.calls == 1
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 5


@pytest.mark.asyncio
async def test_PG_Q05_five_remaining_slots_20_concurrent(pg_env):
    maker = pg_env['maker']
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.02)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(20)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 5
    assert len(rejected) == 15
    assert comp.calls == 5


@pytest.mark.asyncio
async def test_PG_Q19_high_contention_50_concurrent(pg_env):
    maker = pg_env['maker']
    async with maker() as s:
        uid = await _make_user(s)
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.01)
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        results = await asyncio.gather(*[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(50)], return_exceptions=True)
    admitted = [r for r in results if not isinstance(r, Exception)]
    rejected = [r for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429]
    assert len(admitted) == 5
    assert len(rejected) == 45
    assert comp.calls == 5
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == 5

# --- Batch 4B-2: full Q01-Q19 matrix on real PostgreSQL ---
# The authoritative scenario bodies live in test_ai_quota_concurrency.py. Reusing them
# here (with the sqlite_env fixture overridden to a PostgreSQL sessionmaker) proves the
# same assertions hold under real PostgreSQL concurrency instead of duplicating 19 tests.

from backend.tests import test_ai_quota_concurrency as _sqlite_cases  # noqa: E402


@pytest_asyncio.fixture
async def sqlite_env(pg_env):
    return pg_env['maker']


for _name, _fn in list(vars(_sqlite_cases).items()):
    if _name.startswith('test_Q') and callable(_fn):
        _target = f'test_PG_{_name[len("test_"):]}'
        if _target not in globals():  # Q04/Q05/Q19 already have PG-specific bodies above
            globals()[_target] = pytest.mark.asyncio(_fn)


# --- Q20: independent OS processes, separate engines/connections ---

@pytest.mark.asyncio
async def test_PG_Q20_independent_os_process_workers(pg_env):
    maker = pg_env['maker']
    url = pg_env['url']
    async with maker() as s:
        uid = await _make_user(s)
    limit, attempts, workers = 5, 3, 4
    start_at = time.time() + 6.0
    cmd = [sys.executable, '-m', 'backend.tests._quota_pg_worker', url, uid, str(limit), str(start_at), str(attempts)]
    procs = [
        subprocess.Popen(cmd, cwd=str(Path(__file__).resolve().parents[2]), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for _ in range(workers)
    ]
    results = []
    for p in procs:
        out, err = p.communicate(timeout=180)
        assert p.returncode == 0, f'worker failed: {err[-2000:]}'
        results.append(json.loads(out.strip().splitlines()[-1]))
    assert len({r['pid'] for r in results}) == workers  # genuinely separate OS processes
    admitted = sum(r['admitted'] for r in results)
    rejected = sum(r['rejected'] for r in results)
    assert [e for r in results for e in r['other_errors']] == []
    assert admitted == limit
    assert rejected == workers * attempts - limit
    assert sum(r['provider_calls'] for r in results) == limit
    async with maker() as s:
        assert await _count_quota(s, uid, datetime.now(timezone.utc).date()) == limit
