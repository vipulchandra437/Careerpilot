
import os
import subprocess
import sys
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from backend.main import _db_auto_create_enabled, _assert_schema_managed, _expected_alembic_heads


class _S:
    def __init__(self, environment='development', db_auto_create=None):
        self.environment = environment
        self.db_auto_create = db_auto_create


def _alembic(db_path, *args):
    env = os.environ.copy()
    env['DATABASE_URL'] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    env['JWT_SECRET_KEY'] = 'test-secret-key-for-local-only'
    env['APP_ENV'] = 'development'
    r = subprocess.run([sys.executable, '-m', 'alembic', *args], cwd=os.getcwd(), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def test_db_auto_create_defaults():
    assert _db_auto_create_enabled(_S('development', None)) is True
    assert _db_auto_create_enabled(_S('production', None)) is False
    assert _db_auto_create_enabled(_S('staging', None)) is False


def test_db_auto_create_override():
    assert _db_auto_create_enabled(_S('production', True)) is True
    assert _db_auto_create_enabled(_S('development', False)) is False


@pytest.mark.asyncio
async def test_assert_schema_managed_fails_when_uninitialized(tmp_path):
    db = tmp_path / 'empty.db'
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            with pytest.raises(RuntimeError) as e:
                await _assert_schema_managed(conn)
        assert 'alembic upgrade head' in str(e.value).lower() or 'not initialized' in str(e.value).lower()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_fails_when_version_missing(tmp_path):
    db = tmp_path / 'noversion.db'
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            await conn.execute(text('create table users (id text)'))
            await conn.execute(text('create table alembic_version (version_num varchar(32) not null)'))
            with pytest.raises(RuntimeError) as e:
                await _assert_schema_managed(conn)
        assert 'empty' in str(e.value).lower()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_fails_when_outdated(tmp_path):
    db = tmp_path / 'old.db'
    _alembic(db, 'upgrade', '019_dsa_studio_problems')
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            with pytest.raises(RuntimeError) as e:
                await _assert_schema_managed(conn)
        msg = str(e.value).lower()
        assert 'outdated' in msg or 'head' in msg
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_fails_when_unknown_revision(tmp_path):
    db = tmp_path / 'unknown.db'
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            await conn.execute(text('create table users (id text)'))
            await conn.execute(text('create table profile_snapshots (id text, profile_data text)'))
            await conn.execute(text('create table gap_reports (id text)'))
            await conn.execute(text('create table roadmaps (id text, user_id text)'))
            await conn.execute(text('create table interview_sessions (id text)'))
            await conn.execute(text('create table alembic_version (version_num varchar(64) not null)'))
            await conn.execute(text("insert into alembic_version(version_num) values ('not_a_real_revision')"))
            with pytest.raises(RuntimeError) as e:
                await _assert_schema_managed(conn)
        assert 'unknown' in str(e.value).lower()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_fails_when_missing_critical_column(tmp_path):
    db = tmp_path / 'missingcol.db'
    _alembic(db, 'upgrade', 'head')
    # simulate missing column by rebuilding table without profile_data
    import sqlite3
    c = sqlite3.connect(db)
    c.execute('PRAGMA foreign_keys=OFF')
    c.execute('BEGIN')
    c.execute('ALTER TABLE profile_snapshots RENAME TO profile_snapshots_old')
    cols = [r[1] for r in c.execute("PRAGMA table_info(profile_snapshots_old)").fetchall() if r[1] != 'profile_data']
    col_defs = ','.join(cols)
    c.execute(f'CREATE TABLE profile_snapshots ({col_defs})')
    c.execute(f"INSERT INTO profile_snapshots ({col_defs}) SELECT {col_defs} FROM profile_snapshots_old")
    c.execute('DROP TABLE profile_snapshots_old')
    c.execute('COMMIT')
    c.close()

    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            with pytest.raises(RuntimeError) as e:
                await _assert_schema_managed(conn)
        assert 'profile_snapshots.profile_data' in str(e.value)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_passes_when_migrated(tmp_path):
    # DBT08/DBT11: correct revision + valid migrated DB passes
    db = tmp_path / 'migrated.db'
    _alembic(db, 'upgrade', 'head')

    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            await _assert_schema_managed(conn)  # should not raise
            row = (await conn.execute(text('select version_num from alembic_version'))).first()
            assert row and row[0] in _expected_alembic_heads()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_no_mutation(tmp_path):
    # DBT12: validation must not mutate schema/data
    db = tmp_path / 'nomutate.db'
    _alembic(db, 'upgrade', 'head')
    import sqlite3
    c = sqlite3.connect(db)
    before = c.execute("select name, sql from sqlite_master where type='table' order by name").fetchall()
    ver = c.execute("select version_num from alembic_version").fetchall()
    c.close()

    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            await _assert_schema_managed(conn)
    finally:
        await engine.dispose()

    c = sqlite3.connect(db)
    after = c.execute("select name, sql from sqlite_master where type='table' order by name").fetchall()
    ver2 = c.execute("select version_num from alembic_version").fetchall()
    c.close()
    assert before == after
    assert ver == ver2


@pytest.mark.asyncio
async def test_assert_schema_managed_fails_when_missing_critical_table(tmp_path):
    # DBT09
    db = tmp_path / 'missingtable.db'
    _alembic(db, 'upgrade', 'head')
    import sqlite3
    c = sqlite3.connect(db)
    c.execute('PRAGMA foreign_keys=OFF')
    c.execute('DROP TABLE IF EXISTS gap_reports')
    c.commit()
    c.close()
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            with pytest.raises(RuntimeError) as e:
                await _assert_schema_managed(conn)
        assert 'gap_reports' in str(e.value)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_repeated_startup_idempotent(tmp_path):
    # DBT14
    db = tmp_path / 'idem.db'
    _alembic(db, 'upgrade', 'head')
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            await _assert_schema_managed(conn)
        async with engine.begin() as conn:
            await _assert_schema_managed(conn)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_assert_schema_managed_error_has_no_credentials(tmp_path):
    # DBT15
    db = tmp_path / 'nocreds.db'
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            with pytest.raises(RuntimeError) as e:
                await _assert_schema_managed(conn)
        msg = str(e.value)
        assert 'postgresql://' not in msg.lower()
        assert 'password' not in msg.lower()
        assert 'secret' not in msg.lower()
    finally:
        await engine.dispose()
