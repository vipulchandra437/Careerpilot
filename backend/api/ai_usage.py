"""Cross-runtime AI quota admission and usage recording (Batch 4C, RB-08/RB-09).

The Next.js voice runtime authenticates with the user's JWT. It calls `admit`
before any provider dispatch (so voice cannot bypass the daily limit) and
`record` afterwards with provider-derived token counts.

Trust boundary (Batch 4C closure, A7/A8):
- `admit` is the only source of operation ids and persists a durable admission
  row bound to user, purpose and UTC day.
- `record` requires BOTH the user JWT and the server-to-server
  `X-Internal-Auth` secret (never exposed to the browser), and only accepts an
  existing admission owned by that user for the current UTC day.
- Cost is computed HERE from the server pricing table; the caller never
  supplies it. Responses return the stored record, not caller values.
"""
import secrets
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.orchestrator import orchestrator
from backend.api.dependencies import get_current_user
from backend.config import get_settings
from backend.database import get_db
from backend.models.llm_usage import LLMOperationAdmission, LLMUsageLog
from backend.services.usage import record_usage

router = APIRouter(prefix="/ai", tags=["ai-usage"])

MAX_TOKENS = 10_000_000
VOICE_PURPOSE = "voice_interview"


class AdmitResponse(BaseModel):
    admitted: bool
    remaining: int
    operation_id: str


class UsageRecordRequest(BaseModel):
    operation_id: str = Field(min_length=36, max_length=36)
    provider: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=120)
    tokens_in: int = Field(ge=0, le=MAX_TOKENS)
    tokens_out: int = Field(ge=0, le=MAX_TOKENS)
    usage_status: Literal["known", "unknown"] = "known"


class UsageRecordResponse(BaseModel):
    recorded: bool
    cost_usd: float
    cost_status: str


def _require_internal(auth: str | None) -> None:
    secret = get_settings().internal_api_secret
    if not secret or not auth or not secrets.compare_digest(auth, secret):
        raise HTTPException(status_code=403, detail="Internal authentication required")


def _stored_response(row: LLMUsageLog) -> UsageRecordResponse:
    return UsageRecordResponse(
        recorded=True,
        cost_usd=float(row.cost_usd),
        cost_status=row.cost_status or "unknown",
    )


def _matches(row: LLMUsageLog, req: UsageRecordRequest) -> bool:
    return (
        row.provider == req.provider
        and row.model == req.model
        and row.tokens_in == req.tokens_in
        and row.tokens_out == req.tokens_out
        and row.usage_status == req.usage_status
    )


@router.post("/quota/admit", response_model=AdmitResponse)
async def admit_quota(user=Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Atomically reserve one daily AI slot and persist a durable operation id."""
    new_count = await orchestrator.admit(user.id)
    now = datetime.now(timezone.utc)
    admission = LLMOperationAdmission(
        id=str(uuid.uuid4()),
        user_id=str(user.id),
        purpose=VOICE_PURPOSE,
        usage_date=now.date(),
        created_at=now,
    )
    db.add(admission)
    await db.commit()
    return AdmitResponse(
        admitted=True,
        remaining=max(0, orchestrator.daily_limit() - new_count),
        operation_id=admission.id,
    )


@router.post("/usage/record", response_model=UsageRecordResponse)
async def record_usage_endpoint(
    req: UsageRecordRequest,
    x_internal_auth: str | None = Header(default=None, alias="X-Internal-Auth"),
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Persist provider usage for an admitted operation (idempotent, single-use)."""
    _require_internal(x_internal_auth)
    try:
        uuid.UUID(req.operation_id)
    except ValueError:
        raise HTTPException(status_code=422, detail="operation_id must be a UUID")

    admission = (
        await db.execute(select(LLMOperationAdmission).where(LLMOperationAdmission.id == req.operation_id))
    ).scalar_one_or_none()
    if admission is None:
        raise HTTPException(status_code=404, detail="Unknown operation_id (no admission)")
    if admission.user_id != str(user.id):
        raise HTTPException(status_code=403, detail="operation_id belongs to another user")
    if admission.purpose != VOICE_PURPOSE:
        raise HTTPException(status_code=409, detail="admission purpose mismatch")
    if admission.usage_date != datetime.now(timezone.utc).date():
        raise HTTPException(status_code=409, detail="admission is not for the current UTC day")

    existing = (
        await db.execute(
            select(LLMUsageLog).where(
                LLMUsageLog.operation_id == req.operation_id,
                LLMUsageLog.attempt_index == 1,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        if _matches(existing, req):
            return _stored_response(existing)
        raise HTTPException(status_code=409, detail="conflicting usage payload for this operation")

    now = datetime.now(timezone.utc)
    consumed = await db.execute(
        update(LLMOperationAdmission)
        .where(LLMOperationAdmission.id == req.operation_id, LLMOperationAdmission.consumed_at.is_(None))
        .values(consumed_at=now)
    )
    if consumed.rowcount == 0:
        # Concurrent finalization won the race; it is committed by now (row lock).
        existing = (
            await db.execute(
                select(LLMUsageLog).where(
                    LLMUsageLog.operation_id == req.operation_id,
                    LLMUsageLog.attempt_index == 1,
                )
            )
        ).scalar_one_or_none()
        if existing is not None and _matches(existing, req):
            return _stored_response(existing)
        raise HTTPException(status_code=409, detail="operation already finalized with different usage")

    settings = get_settings()
    cost = orchestrator.estimate_cost(req.model, req.tokens_in, req.tokens_out)
    if req.usage_status == "unknown" or req.model not in settings.llm_pricing:
        cost_status = "unknown"
    elif req.tokens_in == 0 and req.tokens_out == 0:
        cost_status = "zero_known"
    else:
        cost_status = "estimated"

    try:
        row = await record_usage(
            db,
            user_id=str(user.id),
            feature=VOICE_PURPOSE,
            model=req.model,
            tokens_in=req.tokens_in,
            tokens_out=req.tokens_out,
            cost_usd=cost,
            operation_id=req.operation_id,
            attempt_index=1,
            usage_status=req.usage_status,
            cost_status=cost_status,
            provider=req.provider,
        )
    except PermissionError:
        raise HTTPException(status_code=403, detail="operation_id belongs to another user")
    await db.commit()
    if row is None:
        raise HTTPException(status_code=409, detail="usage could not be persisted")
    return _stored_response(row)
