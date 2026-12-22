#!/usr/bin/env python
"""Read-only DB verification for Careerpilot (DB-004).

DO NOT RUN against production without explicit authorization.
Performs SELECT/inspection only. No INSERT/UPDATE/DELETE/DDL/migrations.
Prints only schema metadata (no credentials, no row data).
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

REQUIRED_TABLES = [
    "users", "profile_snapshots", "target_role_profiles", "gap_reports", "roadmaps",
    "roadmap_milestones", "interview_sessions", "mentor_conversations", "llm_usage_log",
    "alembic_version",
]
REQUIRED_COLUMNS = {
    "profile_snapshots": ["profile_data"],
    "roadmaps": ["status"],
    "users": ["token_version", "is_active"],
}


def _expected_heads() -> set[str]:
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        root = Path(__file__).resolve().parent.parent
        cfg = Config(str(root / "alembic.ini"))
        cfg.set_main_option("script_location", str(root / "alembic"))
        return set(ScriptDirectory.from_config(cfg).get_heads())
    except Exception:
        return set()


def _known_revisions() -> set[str]:
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        root = Path(__file__).resolve().parent.parent
        cfg = Config(str(root / "alembic.ini"))
        cfg.set_main_option("script_location", str(root / "alembic"))
        return {r.revision for r in ScriptDirectory.from_config(cfg).walk_revisions()}
    except Exception:
        return set()


async def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("ERROR: DATABASE_URL env var is required (read-only target).", file=sys.stderr)
        return 2

    engine = create_async_engine(url)
    problems: list[str] = []
    try:
        async with engine.begin() as conn:
            def _tables(sync_conn):
                return set(inspect(sync_conn).get_table_names())
            tables = await conn.run_sync(_tables)

            if "alembic_version" not in tables:
                problems.append("missing alembic_version table")
                rev = None
            else:
                rows = (await conn.execute(text("SELECT version_num FROM alembic_version"))).fetchall()
                versions = [r[0] for r in rows if r and r[0]]
                if not versions:
                    problems.append("alembic_version is empty")
                    rev = None
                elif len(versions) > 1:
                    problems.append(f"multiple alembic versions: {versions}")
                    rev = versions[0]
                else:
                    rev = versions[0]

            print(f"alembic_version: {rev}")
            heads = _expected_heads()
            known = _known_revisions()
            if heads:
                print(f"expected_head(s): {sorted(heads)}")
            if rev and known and rev not in known:
                problems.append(f"unknown revision: {rev}")
            elif rev and heads and rev not in heads:
                problems.append(f"outdated revision: {rev} (expected one of {sorted(heads)})")

            for t in REQUIRED_TABLES:
                ok = t in tables
                print(f"table {t}: {'OK' if ok else 'MISSING'}")
                if not ok:
                    problems.append(f"missing table: {t}")

            for table, cols in REQUIRED_COLUMNS.items():
                present = set()
                if table in tables:
                    def _cols(sync_conn, table=table):
                        return {c["name"] for c in inspect(sync_conn).get_columns(table)}
                    present = await conn.run_sync(_cols)
                for c in cols:
                    ok = c in present
                    print(f"column {table}.{c}: {'OK' if ok else 'MISSING'}")
                    if not ok:
                        problems.append(f"missing column: {table}.{c}")
    finally:
        await engine.dispose()

    if problems:
        print("RESULT: FAIL")
        for p in problems:
            print(f"- {p}")
        return 1
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        raise SystemExit(130)
