"""Batch 4B-2: migration matrix M01-M20 for the daily LLM quota counter (Alembic 021).

M01-M06 run on SQLite; M07-M20 run on the disposable local PostgreSQL runtime
(skip when unavailable). Read-only against production: never used here.
The M-case IDs are established by this batch (no prior M-matrix existed in the repo).

M01 fresh SQLite upgrade reaches head with llm_daily_usage
M02 fresh SQLite quota PK/unique/indexes correct
M03 fresh SQLite repeat upgrade is a no-op
M04 legacy SQLite at 020: quota table genuinely absent
M05 legacy SQLite 020->021 backfills historical usage (UTC days) and keeps log rows
M06 legacy SQLite repeat upgrade keeps data and does not duplicate counters
M07 fresh PostgreSQL upgrade reaches head with llm_daily_usage
M08 fresh PostgreSQL quota PK/unique/indexes correct
M09 fresh PostgreSQL repeat upgrade is a no-op
M10 legacy PostgreSQL at 020: quota table genuinely absent
M11 legacy PostgreSQL 020->021 upgrade creates the table at head
M12 legacy PostgreSQL backfill counts match llm_usage_log per user/day
M13 legacy PostgreSQL UTC day boundary grouping is correct
M14 legacy PostgreSQL existing user/profile/usage rows remain intact
M15 legacy PostgreSQL repeat upgrade keeps counts and does not duplicate rows
M16 PostgreSQL downgrade 021->020 drops the table; re-upgrade restores backfill
M17 PostgreSQL unique (user_id, usage_date) rejects duplicates
M18 offline PostgreSQL DDL generation includes quota table/indexes
M19 read-only schema verification accepts migrated PostgreSQL at head
M20 runtime reservation consumes migrated backfill then rejects at the limit
"""
import asyncio
import os
import sqlite3
import subprocess
import sys
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.tests._pg_runtime import pg_runtime, pg_unavailable
from backend.tests.test_ai_quota_concurrency_pg import _fake_client, _settings

ROOT = Path(__file__).resolve().parents[2]
REV_020 = "020_profile_data_column"


def _heads() -> set[str]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    return set(ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_heads())


def _alembic(url: str, *args: str) -> str:
    env = os.environ.copy()
    env["DATABASE_URL"] = url
    env["JWT_SECRET_KEY"] = "test-secret-key-for-local-only"
    env["APP_ENV"] = "development"
    r = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def _sqlite(tmp_path: Path, name: str = "m.db") -> tuple[Path, str]:
    db = tmp_path / name
    return db, f"sqlite+aiosqlite:///{db.as_posix()}"


def _sqlite_rev(db: Path) -> str:
    with sqlite3.connect(db) as c:
        return c.execute("select version_num from alembic_version").fetchone()[0]


def _sqlite_tables(db: Path) -> set[str]:
    with sqlite3.connect(db) as c:
        return {r[0] for r in c.execute("select name from sqlite_master where type='table'")}


def _sqlite_seed_usage(db: Path, uid: str, created_ats: list[datetime]) -> None:
    with sqlite3.connect(db) as c:
        c.execute(
            "insert into users(id,email,password_hash,role,is_active,credit_balance,token_version,created_at) values (?,?,?,?,?,?,?,?)",
            (uid, f"{uid[:8]}@example.com", "x", "student", 1, 0, 0, "2026-01-01 00:00:00"),
        )
        for i, ts in enumerate(created_ats):
            c.execute(
                "insert into llm_usage_log(id,user_id,feature,model,tokens_in,tokens_out,cost_usd,created_at) values (?,?,?,?,?,?,?,?)",
                (f"{uid}-log-{i}", uid, "mentor_chat", "m", 1, 1, 0.0, ts.strftime("%Y-%m-%d %H:%M:%S")),
            )
        c.commit()


def _sqlite_quota_rows(db: Path) -> list[tuple]:
    with sqlite3.connect(db) as c:
        return c.execute("select user_id, usage_date, request_count from llm_daily_usage order by usage_date").fetchall()


# ---------------- SQLite: M01-M06 ----------------

def test_M01_fresh_sqlite_upgrade_reaches_head(tmp_path):
    db, url = _sqlite(tmp_path)
    _alembic(url, "upgrade", "head")
    assert _sqlite_rev(db) in _heads()
    assert "llm_daily_usage" in _sqlite_tables(db)


def test_M02_fresh_sqlite_quota_constraints_and_indexes(tmp_path):
    db, url = _sqlite(tmp_path)
    _alembic(url, "upgrade", "head")
    with sqlite3.connect(db) as c:
        pk = [r[1] for r in c.execute("PRAGMA table_info(llm_daily_usage)") if r[5]]
        indexed = {}
        for idx in c.execute("PRAGMA index_list(llm_daily_usage)"):
            name, unique = idx[1], idx[2]
            cols = tuple(r[2] for r in c.execute(f"PRAGMA index_info({name})"))
            indexed[name] = (unique, cols)
    assert pk == ["id"]
    assert (1, ("user_id", "usage_date")) in indexed.values()
    assert "ix_llm_daily_usage_user_id" in indexed
    assert "ix_llm_daily_usage_usage_date" in indexed


def test_M03_fresh_sqlite_repeat_upgrade_is_noop(tmp_path):
    db, url = _sqlite(tmp_path)
    _alembic(url, "upgrade", "head")
    with sqlite3.connect(db) as c:
        c.execute(
            "insert into llm_daily_usage(id,user_id,usage_date,request_count,updated_at) values (?,?,?,?,?)",
            ("keep-me", "u1", date(2026, 1, 2).isoformat(), 3, "2026-01-02 00:00:00"),
        )
        c.commit()
    _alembic(url, "upgrade", "head")
    assert _sqlite_rev(db) in _heads()
    assert _sqlite_quota_rows(db) == [("u1", "2026-01-02", 3)]


def test_M04_legacy_sqlite_at_020_has_no_quota_table(tmp_path):
    db, url = _sqlite(tmp_path)
    _alembic(url, "upgrade", REV_020)
    with sqlite3.connect(db) as c:
        c.execute("drop table if exists llm_daily_usage")
        c.commit()
    assert _sqlite_rev(db) == REV_020
    assert "llm_daily_usage" not in _sqlite_tables(db)


def test_M05_legacy_sqlite_upgrade_backfills_utc_days(tmp_path):
    db, url = _sqlite(tmp_path)
    _alembic(url, "upgrade", REV_020)
    with sqlite3.connect(db) as c:
        c.execute("drop table if exists llm_daily_usage")
        c.commit()
    uid = str(uuid.uuid4())
    # 2 calls on 2026-01-02 UTC (one at 23:59), 1 at 2026-01-03 00:00 UTC
    _sqlite_seed_usage(db, uid, [
        datetime(2026, 1, 2, 10, 0), datetime(2026, 1, 2, 23, 59), datetime(2026, 1, 3, 0, 0),
    ])
    _alembic(url, "upgrade", "head")
    rows = _sqlite_quota_rows(db)
    assert rows == [(uid, "2026-01-02", 2), (uid, "2026-01-03", 1)]
    with sqlite3.connect(db) as c:
        assert c.execute("select count(*) from llm_usage_log").fetchone()[0] == 3
        assert c.execute("select count(*) from users").fetchone()[0] == 1


def test_M06_legacy_sqlite_repeat_upgrade_no_duplicates(tmp_path):
    db, url = _sqlite(tmp_path)
    _alembic(url, "upgrade", REV_020)
    with sqlite3.connect(db) as c:
        c.execute("drop table if exists llm_daily_usage")
        c.commit()
    uid = str(uuid.uuid4())
    _sqlite_seed_usage(db, uid, [datetime(2026, 2, 1, 5, 0)])
    _alembic(url, "upgrade", "head")
    before = _sqlite_quota_rows(db)
    _alembic(url, "upgrade", "head")
    assert _sqlite_quota_rows(db) == before
    assert len(before) == 1


# ---------------- PostgreSQL: M07-M20 ----------------

@pytest.fixture
def pg_db():
    rt = pg_runtime()
    if not rt:
        pg_unavailable()
    dbname = f"cp_m_{uuid.uuid4().hex[:10]}"
    subprocess.check_call(
        [str(rt["psql"]), "-h", rt["host"], "-p", str(rt["port"]), "-U", rt["user"], "-d", "postgres", "-c", f"create database {dbname}"],
        env=rt["env"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    yield {"url": f"postgresql+asyncpg://{rt['user']}:{rt['pw']}@{rt['host']}:{rt['port']}/{dbname}", "dbname": dbname, "rt": rt}
    subprocess.run(
        [str(rt["psql"]), "-h", rt["host"], "-p", str(rt["port"]), "-U", rt["user"], "-d", "postgres", "-c", f"drop database if exists {dbname} with (force)"],
        env=rt["env"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _psql(pg, sql: str, check: bool = True):
    r = subprocess.run(
        [str(pg["rt"]["psql"]), "-h", pg["rt"]["host"], "-p", str(pg["rt"]["port"]), "-U", pg["rt"]["user"], "-d", pg["dbname"], "-t", "-A", "-c", sql],
        env=pg["rt"]["env"], capture_output=True, text=True,
    )
    if check:
        assert r.returncode == 0, r.stderr
    return r


def _pg_quota_rows(pg) -> list[tuple]:
    out = _psql(pg, "select user_id, usage_date, request_count from llm_daily_usage order by usage_date, user_id").stdout.strip()
    return [tuple(line.split("|")) for line in out.splitlines() if line]


def _pg_rev(pg) -> str:
    return _psql(pg, "select version_num from alembic_version").stdout.strip()


async def _insert_legacy_rows(url: str, created_ats: list[datetime], with_profile: bool = True) -> str:
    from backend.models.llm_usage import LLMUsageLog
    from backend.models.profile import ProfileSnapshot
    from backend.models.user import User

    engine = create_async_engine(url)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        uid = str(uuid.uuid4())
        s.add(User(id=uid, email=f"legacy-{uid[:8]}@example.com", password_hash="x"))
        if with_profile:
            s.add(ProfileSnapshot(id=str(uuid.uuid4()), user_id=uid, resume_data={"skills": ["Python", "SQL"]}, profile_data={"skills": ["SQL"]}))
        for ts in created_ats:
            s.add(LLMUsageLog(id=str(uuid.uuid4()), user_id=uid, feature="mentor_chat", model="m", tokens_in=1, tokens_out=1, cost_usd=0.0, created_at=ts))
        await s.commit()
    await engine.dispose()
    return uid


def test_M07_fresh_pg_upgrade_reaches_head(pg_db):
    _alembic(pg_db["url"], "upgrade", "head")
    assert _pg_rev(pg_db) in _heads()
    assert _psql(pg_db, "select to_regclass('public.llm_daily_usage')").stdout.strip() == "llm_daily_usage"


def test_M08_fresh_pg_quota_constraints_and_indexes(pg_db):
    _alembic(pg_db["url"], "upgrade", "head")
    cons = _psql(pg_db, "select conname from pg_constraint where conrelid='llm_daily_usage'::regclass order by 1").stdout.split()
    idx = set(_psql(pg_db, "select indexname from pg_indexes where tablename='llm_daily_usage'").stdout.split())
    assert "llm_daily_usage_pkey" in cons
    assert "uq_llm_daily_usage_user_date" in cons
    assert {"ix_llm_daily_usage_user_id", "ix_llm_daily_usage_usage_date"} <= idx


def test_M09_fresh_pg_repeat_upgrade_is_noop(pg_db):
    _alembic(pg_db["url"], "upgrade", "head")
    _psql(pg_db, "insert into llm_daily_usage(id,user_id,usage_date,request_count,updated_at) values ('keep-me','u1','2026-01-02',3,now())")
    _alembic(pg_db["url"], "upgrade", "head")
    assert _pg_rev(pg_db) in _heads()
    assert _psql(pg_db, "select request_count from llm_daily_usage where id='keep-me'").stdout.strip() == "3"


def _legacy_020(pg_db) -> None:
    _alembic(pg_db["url"], "upgrade", REV_020)
    # 001 builds from current metadata, so a genuine pre-021 DB is emulated by dropping
    # the table a real database stamped at 020 would not have.
    _psql(pg_db, "drop table if exists llm_daily_usage")
    assert _psql(pg_db, "select to_regclass('public.llm_daily_usage')").stdout.strip() == ""


def test_M10_legacy_pg_at_020_has_no_quota_table(pg_db):
    _legacy_020(pg_db)
    assert _pg_rev(pg_db) == REV_020


def test_M11_legacy_pg_upgrade_creates_table_at_head(pg_db):
    _legacy_020(pg_db)
    _alembic(pg_db["url"], "upgrade", "head")
    assert _pg_rev(pg_db) in _heads()
    assert _psql(pg_db, "select to_regclass('public.llm_daily_usage')").stdout.strip() == "llm_daily_usage"


def test_M12_legacy_pg_backfill_counts_match_usage_log(pg_db):
    _legacy_020(pg_db)
    uid = asyncio.run(_insert_legacy_rows(pg_db["url"], [
        datetime(2026, 3, 1, 8, 0, tzinfo=timezone.utc),
        datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc),
        datetime(2026, 3, 2, 7, 0, tzinfo=timezone.utc),
    ]))
    _alembic(pg_db["url"], "upgrade", "head")
    rows = _pg_quota_rows(pg_db)
    assert rows == [(uid, "2026-03-01", "2"), (uid, "2026-03-02", "1")]


def test_M13_legacy_pg_utc_day_boundary_grouping(pg_db):
    _legacy_020(pg_db)
    uid = asyncio.run(_insert_legacy_rows(pg_db["url"], [
        datetime(2026, 4, 1, 23, 59, 59, tzinfo=timezone.utc),
        datetime(2026, 4, 2, 0, 0, 0, tzinfo=timezone.utc),
    ], with_profile=False))
    _alembic(pg_db["url"], "upgrade", "head")
    assert _pg_quota_rows(pg_db) == [(uid, "2026-04-01", "1"), (uid, "2026-04-02", "1")]


def test_M14_legacy_pg_existing_data_intact(pg_db):
    _legacy_020(pg_db)
    uid = asyncio.run(_insert_legacy_rows(pg_db["url"], [datetime(2026, 5, 1, tzinfo=timezone.utc)]))
    _alembic(pg_db["url"], "upgrade", "head")
    assert _psql(pg_db, f"select count(*) from users where id='{uid}'").stdout.strip() == "1"
    assert _psql(pg_db, f"select resume_data::text from profile_snapshots where user_id='{uid}'").stdout.strip() == '{"skills": ["Python", "SQL"]}'
    assert _psql(pg_db, f"select count(*) from llm_usage_log where user_id='{uid}'").stdout.strip() == "1"


def test_M15_legacy_pg_repeat_upgrade_no_duplicates(pg_db):
    _legacy_020(pg_db)
    asyncio.run(_insert_legacy_rows(pg_db["url"], [datetime(2026, 6, 1, tzinfo=timezone.utc)]))
    _alembic(pg_db["url"], "upgrade", "head")
    before = _pg_quota_rows(pg_db)
    _alembic(pg_db["url"], "upgrade", "head")
    assert _pg_quota_rows(pg_db) == before
    assert len(before) == 1


def test_M16_pg_downgrade_and_reupgrade(pg_db):
    _legacy_020(pg_db)
    asyncio.run(_insert_legacy_rows(pg_db["url"], [datetime(2026, 7, 1, tzinfo=timezone.utc)], with_profile=False))
    _alembic(pg_db["url"], "upgrade", "head")
    assert len(_pg_quota_rows(pg_db)) == 1
    _alembic(pg_db["url"], "downgrade", REV_020)
    assert _psql(pg_db, "select to_regclass('public.llm_daily_usage')").stdout.strip() == ""
    _alembic(pg_db["url"], "upgrade", "head")
    assert len(_pg_quota_rows(pg_db)) == 1


def test_M17_pg_unique_user_date_rejects_duplicate(pg_db):
    _alembic(pg_db["url"], "upgrade", "head")
    _psql(pg_db, "insert into llm_daily_usage(id,user_id,usage_date,request_count,updated_at) values ('a1','u1','2026-01-02',0,now())")
    r = _psql(pg_db, "insert into llm_daily_usage(id,user_id,usage_date,request_count,updated_at) values ('a2','u1','2026-01-02',0,now())", check=False)
    assert r.returncode != 0
    assert "uq_llm_daily_usage_user_date" in r.stderr


def test_M18_offline_pg_ddl_includes_quota(pg_db):
    out = _alembic("postgresql+asyncpg://u:p@localhost/db", "upgrade", "head", "--sql")
    assert "CREATE TABLE llm_daily_usage" in out
    assert "uq_llm_daily_usage_user_date" in out


def test_M19_readonly_schema_verification_accepts_head(pg_db):
    _alembic(pg_db["url"], "upgrade", "head")
    env = os.environ.copy()
    env["DATABASE_URL"] = pg_db["url"]
    env["JWT_SECRET_KEY"] = "test-secret-key-for-local-only"
    env["APP_ENV"] = "development"
    r = subprocess.run(
        [sys.executable, "scripts/verify_db_schema.py", "--database-url", pg_db["url"]],
        cwd=str(ROOT), env=env, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.asyncio
async def test_M20_runtime_reservation_uses_migrated_backfill(pg_db):
    from backend.ai.orchestrator import Orchestrator

    _legacy_020(pg_db)
    now = datetime.now(timezone.utc)
    uid = await _insert_legacy_rows(pg_db["url"], [now, now, now, now], with_profile=False)
    _alembic(pg_db["url"], "upgrade", "head")

    engine = create_async_engine(pg_db["url"])
    maker = async_sessionmaker(engine, expire_on_commit=False)
    orch = Orchestrator()
    client, comp = _fake_client()
    orch._get_client = lambda: client
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=5)
        await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
        with pytest.raises(Exception) as e:
            await orch.call_llm("mentor_chat", "p", uuid.UUID(uid))
    assert getattr(e.value, "status_code", None) == 429
    assert comp.calls == 1
    assert _pg_quota_rows(pg_db) == [(uid, now.date().isoformat(), "5")]
    await engine.dispose()
