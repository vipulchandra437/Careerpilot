"""Batch 4C: Alembic 022 usage-accounting migration (fresh + genuine legacy + PG).

Proves the additive migration preserves LLMUsageLog and LLMDailyUsage rows, leaves
historical metadata NULL (legacy/ambiguous), and is idempotent.
"""
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from backend.tests._pg_runtime import pg_runtime, pg_unavailable

ROOT = Path(__file__).resolve().parents[2]
REV_021 = "021_llm_daily_usage_quota"
NEW_COLUMNS = {"operation_id", "attempt_index", "usage_status", "cost_status"}


def _alembic(url: str, *args: str) -> str:
    import os
    env = os.environ.copy()
    env["DATABASE_URL"] = url
    env["JWT_SECRET_KEY"] = "test-secret-key-for-local-only"
    env["APP_ENV"] = "development"
    r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=str(ROOT), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def _heads() -> set[str]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    return set(ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_heads())


def _sqlite_cols(db: Path, table: str) -> set[str]:
    with sqlite3.connect(db) as c:
        return {r[1] for r in c.execute(f"PRAGMA table_info({table})")}


def _sqlite_seed(db: Path) -> None:
    uid = str(uuid.uuid4())
    with sqlite3.connect(db) as c:
        c.execute(
            "insert into users(id,email,password_hash,role,is_active,credit_balance,token_version,created_at) values (?,?,?,?,?,?,?,?)",
            (uid, f"m022-{uid[:8]}@example.com", "x", "student", 1, 0, 0, "2026-01-01 00:00:00"),
        )
        c.execute(
            "insert into llm_usage_log(id,user_id,feature,model,tokens_in,tokens_out,cost_usd,created_at) values (?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), uid, "mentor_chat", "m", 11, 7, 0.001, "2026-01-02 10:00:00"),
        )
        c.execute(
            "insert into llm_daily_usage(id,user_id,usage_date,request_count,updated_at) values (?,?,?,?,?)",
            (str(uuid.uuid4()), uid, "2026-01-02", 3, "2026-01-02 10:00:00"),
        )
        c.commit()
    return uid


def test_M022_fresh_sqlite_has_accounting_columns(tmp_path):
    db = tmp_path / "fresh.db"
    _alembic(f"sqlite+aiosqlite:///{db.as_posix()}", "upgrade", "head")
    assert NEW_COLUMNS <= _sqlite_cols(db, "llm_usage_log")
    with sqlite3.connect(db) as c:
        assert c.execute("select version_num from alembic_version").fetchone()[0] in _heads()


def test_M022_legacy_sqlite_preserves_rows_and_is_repeatable(tmp_path):
    # SQLite note: 001 builds from current metadata, and SQLite cannot drop a
    # constrained/indexed column, so genuine column absence is proven on PostgreSQL
    # below. Here we prove row preservation and repeatability at 021 -> head.
    db = tmp_path / "legacy.db"
    url = f"sqlite+aiosqlite:///{db.as_posix()}"
    _alembic(url, "upgrade", REV_021)
    uid = _sqlite_seed(db)
    _alembic(url, "upgrade", "head")
    with sqlite3.connect(db) as c:
        row = c.execute("select user_id, tokens_in, tokens_out, cost_usd, operation_id, attempt_index, usage_status, cost_status from llm_usage_log").fetchone()
        quota = c.execute("select request_count from llm_daily_usage").fetchone()[0]
    assert row[0] == uid and row[1] == 11 and row[2] == 7 and abs(row[3] - 0.001) < 1e-9
    assert row[4] is None and row[5] is None and row[6] is None and row[7] is None  # legacy stays ambiguous
    assert quota == 3
    _alembic(url, "upgrade", "head")  # repeat upgrade
    with sqlite3.connect(db) as c:
        assert c.execute("select count(*) from llm_usage_log").fetchone()[0] == 1
        assert c.execute("select count(*) from llm_daily_usage").fetchone()[0] == 1


@pytest.mark.asyncio
async def test_M022_pg_legacy_preserves_rows():
    rt = pg_runtime()
    if not rt:
        pg_unavailable()
    dbname = f"cp_m022_{uuid.uuid4().hex[:8]}"
    subprocess.check_call([str(rt["psql"]), "-h", rt["host"], "-p", str(rt["port"]), "-U", rt["user"], "-d", "postgres", "-c", f"create database {dbname}"],
                          env=rt["env"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"postgresql+asyncpg://{rt['user']}:{rt['pw']}@{rt['host']}:{rt['port']}/{dbname}"
    try:
        _alembic(url, "upgrade", REV_021)
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy import text
        engine = create_async_engine(url)
        uid = str(uuid.uuid4())
        async with engine.begin() as c:
            # Genuine pre-022 fixture: remove the columns/constraint a real 021 DB lacks.
            await c.execute(text("alter table llm_usage_log drop constraint if exists uq_llm_usage_operation_attempt"))
            await c.execute(text("drop index if exists ix_llm_usage_log_operation_id"))
            await c.execute(text("alter table llm_usage_log drop column if exists operation_id"))
            await c.execute(text("alter table llm_usage_log drop column if exists attempt_index"))
            await c.execute(text("alter table llm_usage_log drop column if exists usage_status"))
            await c.execute(text("alter table llm_usage_log drop column if exists cost_status"))
            await c.execute(text("alter table llm_usage_log drop column if exists outcome"))
            await c.execute(text("drop table if exists llm_daily_usage"))
            await c.execute(text("drop table if exists llm_operation_admissions"))
            await c.execute(text("insert into users(id,email,password_hash,role,is_active,credit_balance,token_version,created_at) values (:i,:e,'x','student',true,0,0,now())"), {"i": uid, "e": f"m022-{uid[:8]}@example.com"})
            await c.execute(text("insert into llm_usage_log(id,user_id,feature,model,tokens_in,tokens_out,cost_usd,created_at) values (:i,:u,'mentor_chat','m',9,4,0.002,now())"), {"i": str(uuid.uuid4()), "u": uid})
        await engine.dispose()
        _alembic(url, "upgrade", "head")
        engine = create_async_engine(url)
        async with engine.begin() as c:
            row = (await c.execute(text("select user_id, tokens_in, operation_id, usage_status from llm_usage_log"))).one()
            adm = (await c.execute(text("select to_regclass('public.llm_operation_admissions')"))).scalar_one()
            prov = (await c.execute(text("select count(*) from information_schema.columns where table_name='llm_usage_log' and column_name='provider'"))).scalar_one()
            outcome = (await c.execute(text("select count(*) from information_schema.columns where table_name='llm_usage_log' and column_name='outcome'"))).scalar_one()
        await engine.dispose()
        assert row[0] == uid and row[1] == 9 and row[2] is None and row[3] is None
        assert adm == "llm_operation_admissions"
        assert prov == 1
        assert outcome == 1
    finally:
        subprocess.run([str(rt["psql"]), "-h", rt["host"], "-p", str(rt["port"]), "-U", rt["user"], "-d", "postgres", "-c", f"drop database if exists {dbname} with (force)"],
                       env=rt["env"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def test_M023_fresh_sqlite_has_operation_admissions(tmp_path):
    db = tmp_path / "fresh23.db"
    _alembic(f"sqlite+aiosqlite:///{db.as_posix()}", "upgrade", "head")
    with sqlite3.connect(db) as c:
        tables = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
        cols = {r[1] for r in c.execute("PRAGMA table_info(llm_usage_log)")}
    assert "llm_operation_admissions" in tables
    assert "provider" in cols


def test_M023_legacy_sqlite_at_022_preserves_rows(tmp_path):
    db = tmp_path / "legacy23.db"
    url = f"sqlite+aiosqlite:///{db.as_posix()}"
    _alembic(url, "upgrade", "022_llm_usage_accounting")
    uid = _sqlite_seed(db)
    _alembic(url, "upgrade", "head")
    with sqlite3.connect(db) as c:
        assert c.execute("select count(*) from llm_usage_log where user_id=?", (uid,)).fetchone()[0] == 1
        assert c.execute("select request_count from llm_daily_usage").fetchone()[0] == 3
        assert "llm_operation_admissions" in {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
    _alembic(url, "upgrade", "head")


def test_M024_fresh_and_legacy_sqlite(tmp_path):
    db = tmp_path / "fresh24.db"
    url = f"sqlite+aiosqlite:///{db.as_posix()}"
    _alembic(url, "upgrade", "head")
    with sqlite3.connect(db) as c:
        assert "outcome" in {r[1] for r in c.execute("PRAGMA table_info(llm_usage_log)")}
    db2 = tmp_path / "legacy24.db"
    url2 = f"sqlite+aiosqlite:///{db2.as_posix()}"
    _alembic(url2, "upgrade", "023_llm_operation_admissions")
    uid = _sqlite_seed(db2)
    _alembic(url2, "upgrade", "head")
    with sqlite3.connect(db2) as c:
        assert c.execute("select count(*) from llm_usage_log where user_id=?", (uid,)).fetchone()[0] == 1
        assert c.execute("select request_count from llm_daily_usage").fetchone()[0] == 3
    _alembic(url2, "upgrade", "head")
