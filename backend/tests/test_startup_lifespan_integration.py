
import os
import subprocess
import sys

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
