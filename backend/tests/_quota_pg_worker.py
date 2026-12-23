"""Subprocess worker for PostgreSQL quota Q20: one independent OS process with its own engine.

Invoked by test_PG_Q20_independent_os_process_workers as:
  python -m backend.tests._quota_pg_worker <db_url> <user_id> <limit> <start_epoch> <attempts>
Prints one JSON line with admitted/rejected/provider-call counts. Mocked provider only.
"""
import asyncio
import json
import os
import sys
import time
import uuid
from unittest.mock import patch

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.ai.orchestrator import Orchestrator
from backend.tests.test_ai_quota_concurrency_pg import _fake_client, _settings


async def main(url: str, uid: str, limit: int, start_at: float, attempts: int) -> None:
    engine = create_async_engine(url)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    orch = Orchestrator()
    client, comp = _fake_client(delay=0.05)
    orch._get_client = lambda: client
    while time.time() < start_at:  # shared wall-clock start barrier across processes
        await asyncio.sleep(0.005)
    with patch("backend.database.async_session", maker), patch("backend.ai.orchestrator.settings") as st:
        _settings(st, llm_daily_call_limit=limit)
        results = await asyncio.gather(
            *[orch.call_llm("mentor_chat", "p", uuid.UUID(uid)) for _ in range(attempts)],
            return_exceptions=True,
        )
    admitted = sum(1 for r in results if not isinstance(r, Exception))
    rejected = sum(1 for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) == 429)
    other = [repr(r) for r in results if isinstance(r, Exception) and getattr(r, "status_code", None) != 429]
    print(json.dumps({"pid": os.getpid(), "admitted": admitted, "rejected": rejected, "other_errors": other, "provider_calls": comp.calls}))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5])))
