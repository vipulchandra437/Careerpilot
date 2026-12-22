
import os
import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient


def _alembic(db_path, *args):
    env = os.environ.copy()
    env['DATABASE_URL'] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    env['JWT_SECRET_KEY'] = 'test-secret-key-for-local-only'
    env['APP_ENV'] = 'development'
    r = subprocess.run([sys.executable, '-m', 'alembic', *args], cwd=os.getcwd(), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def _client_for_db(tmp_path, name, *, auto_create: str, env: str = 'development'):
    db = tmp_path / name
    saved = {k: os.environ.get(k) for k in ('DATABASE_URL','JWT_SECRET_KEY','APP_ENV','DB_AUTO_CREATE')}
    os.environ['DATABASE_URL'] = f"sqlite+aiosqlite:///{db.as_posix()}"
    os.environ['JWT_SECRET_KEY'] = 'test-secret-key-for-local-only'
    os.environ['APP_ENV'] = env
    os.environ['DB_AUTO_CREATE'] = auto_create
    from backend.config import get_settings
    get_settings.cache_clear()
    import backend.database as dbmod
    import backend.main as mainmod
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    new_engine = create_async_engine(os.environ['DATABASE_URL'])
    old = (dbmod.engine, dbmod.async_session, mainmod.engine, mainmod._db_ready, saved)
    dbmod.engine = new_engine
    dbmod.async_session = async_sessionmaker(new_engine, class_=AsyncSession, expire_on_commit=False)
    mainmod.engine = new_engine
    mainmod._db_ready = False
    try:
        client = TestClient(mainmod.app)
        client.__enter__()
    except Exception:
        try:
            import asyncio
            asyncio.run(new_engine.dispose())
        except Exception:
            pass
        dbmod.engine, dbmod.async_session, mainmod.engine, mainmod._db_ready, saved = old
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        get_settings.cache_clear()
        raise
    client._restore = (*old, new_engine)
    return client


def _restore_client(client):
    import backend.database as dbmod
    import backend.main as mainmod
    old_engine_db, old_session_db, old_engine_main, old_ready, saved, new_engine = client._restore
    try:
        try:
            client.__exit__(None, None, None)
        except Exception:
            client.close()
    finally:
        try:
            import asyncio
            asyncio.run(new_engine.dispose())
        except Exception:
            pass
        dbmod.engine = old_engine_db
        dbmod.async_session = old_session_db
        mainmod.engine = old_engine_main
        mainmod._db_ready = old_ready
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        from backend.config import get_settings
        get_settings.cache_clear()


def test_dev_lifespan_initializes_empty_disposable_db(tmp_path):
    c = _client_for_db(tmp_path, 'dev.db', auto_create='true', env='development')
    try:
        r = c.get('/api/health')
        assert r.status_code == 200
    finally:
        _restore_client(c)


def test_lifespan_accepts_migrated_db_when_auto_create_disabled(tmp_path):
    db = tmp_path / 'migrated.db'
    _alembic(db, 'upgrade', 'head')
    c = _client_for_db(tmp_path, 'migrated.db', auto_create='false', env='development')
    try:
        r = c.get('/api/health')
        assert r.status_code == 200
    finally:
        _restore_client(c)

def _pg_runtime():
    base = Path(os.environ.get('CAREERPILOT_PG_RUNTIME', r'C:\Users\ranav\AppData\Local\Temp\careerpilot-pg-runtime'))
    pg = base / 'pgsql' / 'bin' / 'psql.exe'
    pwfile = base / 'pw.txt'
    if not pg.exists() or not pwfile.exists():
        return None
    pw = pwfile.read_text(encoding='utf-8').strip()
    port = int(os.environ.get('CAREERPILOT_PG_PORT', '55432'))
    # Skip when disposable server is not running (local-only temp runtime).
    env = os.environ.copy()
    env['PGPASSWORD'] = pw
    probe = subprocess.run(
        [str(base / 'pgsql' / 'bin' / 'psql.exe'), '-h', '127.0.0.1', '-p', str(port), '-U', 'postgres', '-d', 'postgres', '-c', 'select 1'],
        capture_output=True, text=True, env=env,
    )
    if probe.returncode != 0:
        return None
    return {'base': base, 'pg': base / 'pgsql', 'pw': pw, 'port': port}


def _pg_run(args, env=None):
    r = subprocess.run(args, capture_output=True, text=True, env=env)
    return r


def _pg_create_db(dbname):
    rt = _pg_runtime()
    if not rt:
        return None
    env = os.environ.copy()
    env['PGPASSWORD'] = rt['pw']
    psql = str(rt['pg'] / 'bin' / 'psql.exe')
    # drop/create fresh disposable db
    _pg_run([psql,'-h','127.0.0.1','-p',str(rt['port']),'-U','postgres','-d','postgres','-c',f'DROP DATABASE IF EXISTS {dbname}'], env)
    r = _pg_run([psql,'-h','127.0.0.1','-p',str(rt['port']),'-U','postgres','-d','postgres','-c',f'CREATE DATABASE {dbname}'], env)
    assert r.returncode == 0, r.stdout + r.stderr
    return f"postgresql+asyncpg://postgres:{rt['pw']}@127.0.0.1:{rt['port']}/{dbname}"


def _client_for_pg_url(db_url, *, auto_create: str, env: str = 'development', extra_env=None):
    saved = {k: os.environ.get(k) for k in ('DATABASE_URL','JWT_SECRET_KEY','APP_ENV','DB_AUTO_CREATE','GITHUB_TOKEN_ENCRYPTION_KEY','OPENROUTER_API_KEY','S3_ENDPOINT_URL','S3_ACCESS_KEY','S3_SECRET_KEY','S3_BUCKET','JUDGE0_URL','JUDGE0_AUTH_HEADERS','VERCEL_ENV')}
    os.environ['DATABASE_URL'] = db_url
    os.environ['JWT_SECRET_KEY'] = 'test-secret-key-for-local-only-1234567890'
    os.environ['APP_ENV'] = env
    os.environ['DB_AUTO_CREATE'] = auto_create
    if extra_env:
        os.environ.update(extra_env)
    from backend.config import get_settings
    get_settings.cache_clear()
    import backend.database as dbmod
    import backend.main as mainmod
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    new_engine = create_async_engine(os.environ['DATABASE_URL'])
    old = (dbmod.engine, dbmod.async_session, mainmod.engine, mainmod._db_ready, saved)
    dbmod.engine = new_engine
    dbmod.async_session = async_sessionmaker(new_engine, class_=AsyncSession, expire_on_commit=False)
    mainmod.engine = new_engine
    mainmod._db_ready = False
    try:
        client = TestClient(mainmod.app)
        client.__enter__()
    except Exception:
        try:
            import asyncio
            asyncio.run(new_engine.dispose())
        except Exception:
            pass
        dbmod.engine, dbmod.async_session, mainmod.engine, mainmod._db_ready, saved = old
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        get_settings.cache_clear()
        raise
    client._restore = (*old, new_engine)
    return client



def test_production_startup_rejects_unmigrated_database():
    import pytest
    rt = _pg_runtime()
    if not rt:
        pytest.skip('disposable postgres runtime not available')
    url = _pg_create_db('cp_unmigrated')
    # production config requires strict envs and non-sqlite DB
    extra = {
        'GITHUB_TOKEN_ENCRYPTION_KEY': 'test-github-key-for-local-only-1234567890',
        'OPENROUTER_API_KEY': 'sk-or-test-key-not-real',
        'S3_ENDPOINT_URL': 'https://s3.example.com',
        'S3_ACCESS_KEY': 'testkey',
        'S3_SECRET_KEY': 'testsecret',
        'S3_BUCKET': 'test-bucket',
        'JUDGE0_URL': 'https://judge0.example.com',
        'JUDGE0_AUTH_HEADERS': '{"X-Auth-Token":"test"}',
    }
    try:
        _client_for_pg_url(url, auto_create='false', env='production', extra_env=extra)
        assert False, 'expected startup failure'
    except RuntimeError as e:
        assert 'alembic_version' in str(e) or 'schema' in str(e).lower() or 'startup' in str(e).lower()


def test_staging_startup_rejects_outdated_migration_revision():
    import pytest
    rt = _pg_runtime()
    if not rt:
        pytest.skip('disposable postgres runtime not available')
    url = _pg_create_db('cp_outdated')
    # migrate only to 019, leaving schema outdated relative to head
    env = {k:v for k,v in os.environ.items() if k not in ('JUDGE0_AUTH_HEADERS','S3_ENDPOINT_URL','S3_ACCESS_KEY','S3_SECRET_KEY','S3_BUCKET','JUDGE0_URL','GITHUB_TOKEN_ENCRYPTION_KEY','OPENROUTER_API_KEY')}
    env['DATABASE_URL'] = url
    env['JWT_SECRET_KEY'] = 'test-secret-key-for-local-only-1234567890'
    env['APP_ENV'] = 'development'
    r = subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', '019_dsa_studio_problems'], cwd=os.getcwd(), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    try:
        _client_for_pg_url(url, auto_create='false', env='staging')
        assert False, 'expected startup failure'
    except RuntimeError as e:
        msg = str(e).lower()
        assert 'outdated' in msg or 'alembic' in msg or 'migration' in msg or 'schema' in msg
