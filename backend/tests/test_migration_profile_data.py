"""DB-003: profile_data must exist as explicit schema and be backfilled on legacy DBs."""

import sqlite3
from pathlib import Path
from types import SimpleNamespace

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

import backend.models  # noqa: F401 - register tables
from backend.database import Base

ROOT = Path(__file__).resolve().parents[2]


def _config(db_path: Path) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    return cfg


def test_profile_data_column_in_model_metadata():
    assert "profile_data" in Base.metadata.tables["profile_snapshots"].c


def test_upgrade_020_adds_profile_data_and_preserves_rows(tmp_path, monkeypatch):
    db_path = tmp_path / "pre_020.db"
    url = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    monkeypatch.setattr("backend.config.get_settings", lambda: SimpleNamespace(database_url=url))
    cfg = _config(db_path)

    command.upgrade(cfg, "019_dsa_studio_problems")
    # 001_initial uses create_all(current metadata), so simulate a real legacy DB
    # by rebuilding profile_snapshots without profile_data.
    with sqlite3.connect(db_path) as conn:
        conn.executescript("""
        PRAGMA foreign_keys=OFF;
        CREATE TABLE profile_snapshots_old (
          id VARCHAR(36) PRIMARY KEY,
          user_id VARCHAR(36) NOT NULL,
          full_name TEXT,
          headline TEXT,
          bio TEXT,
          location TEXT,
          phone TEXT,
          website TEXT,
          linkedin_url TEXT,
          github_url TEXT,
          avatar_key TEXT,
          resume_data JSON,
          github_data JSON,
          linkedin_data JSON,
          computed_at DATETIME NOT NULL
        );
        INSERT INTO profile_snapshots_old(id,user_id,full_name,resume_data,computed_at)
          VALUES ('p1','u1','Alex','{"skills":["Python"]}','2026-01-01T00:00:00');
        DROP TABLE profile_snapshots;
        ALTER TABLE profile_snapshots_old RENAME TO profile_snapshots;
        PRAGMA foreign_keys=ON;
        """)
    assert "profile_data" not in {c["name"] for c in inspect(create_engine(f"sqlite:///{db_path.as_posix()}")).get_columns("profile_snapshots")}

    command.upgrade(cfg, "head")

    cols = {c["name"] for c in inspect(create_engine(f"sqlite:///{db_path.as_posix()}")).get_columns("profile_snapshots")}
    assert "profile_data" in cols
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT full_name, resume_data, profile_data FROM profile_snapshots WHERE id='p1'").fetchone()
    assert row[0] == "Alex"
    assert '"Python"' in row[1]
    assert row[2] is None

    # idempotent
    command.upgrade(cfg, "head")
    with sqlite3.connect(db_path) as conn:
        row2 = conn.execute("SELECT full_name FROM profile_snapshots WHERE id='p1'").fetchone()
    assert row2[0] == "Alex"
