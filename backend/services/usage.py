"""Idempotent LLM usage persistence (Batch 4C).

One row per (logical operation, provider attempt), enforced by
`uq_llm_usage_operation_attempt`. Historical rows have NULL metadata and remain
legacy/ambiguous - never silently reinterpreted as a known true zero.

Concurrent duplicate finalization is handled with a savepoint: the losing writer
gets an IntegrityError, the savepoint rolls back, and the caller's transaction
stays usable. Rows without an operation id (legacy callers) are always inserted.
"""
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

import inspect

from backend.models.llm_usage import LLMUsageLog


async def record_usage(
    db: AsyncSession,
    *,
    user_id: str,
    feature: str,
    model: str,
    tokens_in: int,
    tokens_out: int,
    cost_usd: float,
    operation_id: str | None = None,
    attempt_index: int = 1,
    usage_status: str = "known",
    cost_status: str = "estimated",
    provider: str | None = None,
    outcome: str | None = None,
) -> LLMUsageLog | None:
    """Persist one usage row idempotently; returns the existing row on replay."""
    if operation_id:
        existing = (
            await db.execute(
                select(LLMUsageLog).where(
                    LLMUsageLog.operation_id == operation_id,
                    LLMUsageLog.attempt_index == attempt_index,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.user_id != user_id:
                raise PermissionError("operation id belongs to another user")
            return existing

    row = LLMUsageLog(
        user_id=user_id,
        feature=feature,
        model=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=cost_usd,
        operation_id=operation_id,
        attempt_index=attempt_index if operation_id else None,
        usage_status=usage_status,
        cost_status=cost_status,
        provider=provider,
        outcome=outcome,
    )
    try:
        if isinstance(db, AsyncSession):
            # Savepoint keeps the caller's transaction usable after a conflict.
            async with db.begin_nested():
                db.add(row)
                await db.flush()
        else:  # lightweight/mocked sessions in unit tests
            added = db.add(row)
            if inspect.isawaitable(added):
                await added
            await db.flush()
        return row
    except IntegrityError:
        if not operation_id:
            raise
        # Another finalizer committed the same (operation, attempt) first.
        existing = (
            await db.execute(
                select(LLMUsageLog).where(
                    LLMUsageLog.operation_id == operation_id,
                    LLMUsageLog.attempt_index == attempt_index,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            # An unrelated integrity error must not be reported as a duplicate.
            raise
        if existing.user_id != user_id:
            raise PermissionError("operation id belongs to another user")
        return existing
