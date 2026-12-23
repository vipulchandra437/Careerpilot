#!/usr/bin/env python
"""Read-only schema verification for CareerPilot (CI/local).

Checks Alembic revision, required tables/columns, PKs, FKs, and key indexes.
No writes. No secrets printed.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

# Authoritative required tables (DSA is Challenge-based; problem/submission are orphan models).
REQUIRED_TABLES = [
    "users",
    "profile_snapshots",
    "target_role_profiles",
    "gap_reports",
    "roadmaps",
    "roadmap_milestones",
    "interview_sessions",
    "mentor_conversations",
    "mentor_messages",
    "interview_turns",
    "interview_weak_topics",
    "interview_feedback",
    "llm_usage_log",
    "llm_daily_usage",
    "llm_operation_admissions",
    "alembic_version",
    "challenges",
    "challenge_attempts",
    "challenge_progress",
    "user_problem_progress",
    "daily_challenges",
]
REQUIRED_COLUMNS = {
    "profile_snapshots": ["profile_data"],
    "roadmaps": ["status"],
    "users": ["token_version", "is_active"],
    "llm_usage_log": ["operation_id", "attempt_index", "usage_status", "cost_status", "provider", "outcome"],
}
# Key indexes expected to exist (names from migrations/models).
REQUIRED_INDEXES = {
    "users": ["ix_users_email"],
    "profile_snapshots": ["ix_profile_snapshots_user_id"],
    "gap_reports": ["ix_gap_reports_snapshot_id"],
    "roadmap_milestones": ["ix_roadmap_milestones_roadmap_id"],
    "interview_sessions": ["ix_interview_sessions_user_id"],
    "challenges": ["ix_challenges_slug"],
    "challenge_attempts": ["ix_challenge_attempts_user_id"],
    "user_problem_progress": ["ix_user_problem_progress_user_id"],
}
# Important FKs (table, constrained columns) that must exist in current schema.
REQUIRED_FOREIGN_KEYS = [
    ("roadmap_milestones", {"roadmap_id"}),
    ("interview_turns", {"session_id"}),
    ("interview_weak_topics", {"session_id"}),
    ("interview_feedback", {"session_id"}),
    ("mentor_messages", {"user_id"}),
    ("mentor_conversations", {"user_id"}),
]


def _expected_heads() -> set[str]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    return set(ScriptDirectory.from_config(cfg).get_heads())


def _known_revisions() -> set[str]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    return {r.revision for r in ScriptDirectory.from_config(cfg).walk_revisions()}


async def verify(database_url: str) -> list[str]:
    engine = create_async_engine(database_url)
    problems: list[str] = []
    try:
        async with engine.begin() as conn:
            def _inspect(sync_conn):
                insp = inspect(sync_conn)
                tables = set(insp.get_table_names())
                info = {"tables": tables, "columns": {}, "pks": {}, "indexes": {}, "fks": {}}
                for t in tables:
                    info["columns"][t] = {c["name"] for c in insp.get_columns(t)}
                    pk = insp.get_pk_constraint(t) or {}
                    info["pks"][t] = set(pk.get("constrained_columns") or [])
                    info["indexes"][t] = {i["name"] for i in insp.get_indexes(t)}
                    info["fks"][t] = [set(fk.get("constrained_columns") or []) for fk in insp.get_foreign_keys(t)]
                return info

            info = await conn.run_sync(_inspect)
            tables = info["tables"]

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
            print(f"expected_head(s): {sorted(heads)}")
            if rev and rev not in known:
                problems.append(f"unknown revision: {rev}")
            elif rev and heads and rev not in heads:
                problems.append(f"outdated revision: {rev} (expected one of {sorted(heads)})")

            for t in REQUIRED_TABLES:
                ok = t in tables
                print(f"table {t}: {'OK' if ok else 'MISSING'}")
                if not ok:
                    problems.append(f"missing table: {t}")

            for t in REQUIRED_TABLES:
                if t == "alembic_version":
                    continue
                if t in tables and not info["pks"].get(t):
                    problems.append(f"missing primary key: {t}")
                    print(f"pk {t}: MISSING")
                elif t in tables:
                    print(f"pk {t}: OK")

            for table, cols in REQUIRED_COLUMNS.items():
                present = info["columns"].get(table, set())
                for c in cols:
                    ok = c in present
                    print(f"column {table}.{c}: {'OK' if ok else 'MISSING'}")
                    if not ok:
                        problems.append(f"missing column: {table}.{c}")

            for table, expected_cols in REQUIRED_FOREIGN_KEYS:
                fks = info["fks"].get(table, [])
                ok = any(expected_cols.issubset(fk) for fk in fks)
                print(f"fk {table}({','.join(sorted(expected_cols))}): {'OK' if ok else 'MISSING'}")
                if not ok:
                    problems.append(f"missing foreign key: {table}({','.join(sorted(expected_cols))})")

            for table, idx_names in REQUIRED_INDEXES.items():
                present = info["indexes"].get(table, set())
                for idx in idx_names:
                    ok = idx in present
                    print(f"index {table}.{idx}: {'OK' if ok else 'MISSING'}")
                    if not ok:
                        problems.append(f"missing index: {table}.{idx}")
    finally:
        await engine.dispose()
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    args = ap.parse_args()
    if not args.database_url:
        print("ERROR: DATABASE_URL or --database-url required", file=sys.stderr)
        return 2
    problems = asyncio.run(verify(args.database_url))
    if problems:
        print("RESULT: FAIL")
        for p in problems:
            print(f"- {p}")
        return 1
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
