
import json
import os
import sqlite3
import subprocess
import sys
import uuid


def _alembic(db_path, *args):
    env = os.environ.copy()
    env['DATABASE_URL'] = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    env['JWT_SECRET_KEY'] = 'test-secret-key-for-local-only'
    env['APP_ENV'] = 'development'
    r = subprocess.run([sys.executable, '-m', 'alembic', *args], cwd=os.getcwd(), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def _cols(db, table):
    c = sqlite3.connect(db)
    cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()]
    c.close()
    return cols


def test_migration_020_adds_profile_data_and_preserves_rows(tmp_path):
    # Genuine pre-020 fixture: schema at 019, then remove profile_data if present
    # (migration 001 uses current metadata so 019 may include it; we assert absence before 020).
    db = tmp_path / 'pre020.db'
    _alembic(db, 'upgrade', '019_dsa_studio_problems')

    # Insert synthetic data before mutating schema.
    c = sqlite3.connect(db)
    uid = str(uuid.uuid4())
    pid = str(uuid.uuid4())
    resume = json.dumps({"skills": ["Python", "SQL"], "projects": [{"name": "Portfolio"}]})
    user_cols_info = c.execute("PRAGMA table_info(users)").fetchall()
    user_row = {'id': uid, 'email': 'pre020@example.com', 'password_hash': 'hash', 'role': 'student', 'is_active': 1, 'credit_balance': 0, 'token_version': 0}
    defaults = {'role': 'student', 'is_active': 1, 'credit_balance': 0, 'token_version': 0}
    cols = []
    vals = []
    for _cid, name, typ, notnull, dflt, pk in user_cols_info:
        if name in user_row:
            cols.append(name)
            vals.append(user_row[name])
        elif notnull and dflt is None and not pk:
            if name in defaults:
                cols.append(name)
                vals.append(defaults[name])
            elif typ.upper() in ('INTEGER', 'BOOLEAN'):
                cols.append(name)
                vals.append(0)
            else:
                cols.append(name)
                vals.append('')
    c.execute(f"insert into users({','.join(cols)}) values ({','.join(['?'] * len(cols))})", vals)
    # build insert based on existing columns
    ps_cols_info = c.execute("PRAGMA table_info(profile_snapshots)").fetchall()
    base = {'id': pid, 'user_id': uid, 'resume_data': resume, 'github_data': '{}', 'linkedin_data': '{}', 'raw_text': 'resume text', 'computed_at': '2026-01-01 00:00:00'}
    defaults = {'github_data': '{}', 'linkedin_data': '{}', 'raw_text': '', 'computed_at': '2026-01-01 00:00:00'}
    cols = []
    vals = []
    for _cid, name, typ, notnull, dflt, pk in ps_cols_info:
        if name in base:
            cols.append(name)
            vals.append(base[name])
        elif notnull and dflt is None and not pk:
            if name in defaults:
                cols.append(name)
                vals.append(defaults[name])
            elif typ.upper() in ('INTEGER', 'BOOLEAN'):
                cols.append(name)
                vals.append(0)
            else:
                cols.append(name)
                vals.append('')
    c.execute(f"insert into profile_snapshots({','.join(cols)}) values ({','.join(['?'] * len(cols))})", vals)
    c.commit()
    c.close()

    # Ensure genuine pre-020 condition: profile_data absent.
    if 'profile_data' in _cols(db, 'profile_snapshots'):
        c = sqlite3.connect(db)
        c.execute('PRAGMA foreign_keys=OFF')
        c.execute('BEGIN')
        c.execute('ALTER TABLE profile_snapshots RENAME TO profile_snapshots_old')
        old_cols = [r[1] for r in c.execute("PRAGMA table_info(profile_snapshots_old)").fetchall() if r[1] != 'profile_data']
        col_defs = ','.join(old_cols)
        c.execute(f'CREATE TABLE profile_snapshots ({col_defs})')
        c.execute(f"INSERT INTO profile_snapshots ({col_defs}) SELECT {col_defs} FROM profile_snapshots_old")
        c.execute('DROP TABLE profile_snapshots_old')
        c.execute('COMMIT')
        c.close()
        # Fix alembic version to 019 so upgrade head runs 020
        c = sqlite3.connect(db)
        c.execute("update alembic_version set version_num='019_dsa_studio_problems'")
        c.commit()
        c.close()

    assert 'profile_data' not in _cols(db, 'profile_snapshots')
    # precondition: revision 019
    c = sqlite3.connect(db)
    rev = c.execute("select version_num from alembic_version").fetchone()[0]
    user_count = c.execute("select count(*) from users").fetchone()[0]
    profile_row = c.execute("select resume_data from profile_snapshots where id=?", (pid,)).fetchone()
    c.close()
    assert rev == '019_dsa_studio_problems'
    assert user_count == 1
    assert json.loads(profile_row[0])['skills'] == ["Python", "SQL"]

    # Run migration 020
    _alembic(db, 'upgrade', 'head')

    c = sqlite3.connect(db)
    rev2 = c.execute("select version_num from alembic_version").fetchone()[0]
    cols2 = [r[1] for r in c.execute("PRAGMA table_info(profile_snapshots)").fetchall()]
    user_count2 = c.execute("select count(*) from users").fetchone()[0]
    row = c.execute("select resume_data, profile_data from profile_snapshots where id=?", (pid,)).fetchone()
    c.close()

    # revision should be current head
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    cfg = Config('alembic.ini')
    heads = set(ScriptDirectory.from_config(cfg).get_heads())
    assert rev2 in heads
    assert 'profile_data' in cols2
    assert user_count2 == 1
    assert json.loads(row[0])['skills'] == ["Python", "SQL"]
    # profile_data was absent before; after migration should be NULL (nullable) - existing rows safe
    assert row[1] is None or json.loads(row[1]) is None or isinstance(json.loads(row[1]), (dict, list))

    # idempotency
    _alembic(db, 'upgrade', 'head')
    c = sqlite3.connect(db)
    rev3 = c.execute("select version_num from alembic_version").fetchone()[0]
    user_count3 = c.execute("select count(*) from users").fetchone()[0]
    row3 = c.execute("select resume_data from profile_snapshots where id=?", (pid,)).fetchone()
    c.close()
    assert rev3 == rev2
    assert user_count3 == 1
    assert json.loads(row3[0])['skills'] == ["Python", "SQL"]
