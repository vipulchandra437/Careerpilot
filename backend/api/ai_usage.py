"""Cross-runtime AI quota admission and usage recording (Batch 4C, RB-08/RB-09).

The Next.js voice interview path authenticates with the same JWT as this backend.
It calls `admit` before any provider dispatch (so voice cannot bypass the daily
limit) and `record` afterwards with provider-derived token counts. Cost is
computed HERE from the server pricing table - the caller never supplies it.
"""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.orchestrator import orchestrator
from backend.api.dependencies import get_current_user
from backend.config import get_settings
from backend.database import get_db
from backend.services.usage import record_usage

router = APIRouter(prefix="/ai", tags=["ai-usage"])

MAX_TOKENS = 10_000_000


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


@router.post("/quota/admit", response_model=AdmitResponse)
async def admit_quota(user=Depends(get_current_user)):
    """Atomically reserve one daily AI slot for the authenticated user."""
    new_count = await orchestrator.admit(user.id)
    limit = orchestrator.daily_limit()
    return AdmitResponse(
        admitted=True,
        remaining=max(0, limit - new_count),
        operation_id=str(uuid.uuid4()),
    )


@router.post("/usage/record", response_model=UsageRecordResponse)
async def record_usage_endpoint(
    req: UsageRecordRequest,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Persist provider usage for an admitted operation (idempotent per operation)."""
    try:
        uuid.UUID(req.operation_id)
    except ValueError:
        raise HTTPException(status_code=422, detail="operation_id must be a UUID")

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
            feature="voice_interview",
            model=req.model,
            tokens_in=req.tokens_in,
            tokens_out=req.tokens_out,
            cost_usd=cost,
            operation_id=req.operation_id,
            attempt_index=1,
            usage_status=req.usage_status,
            cost_status=cost_status,
        )
    except PermissionError:
        raise HTTPException(status_code=409, detail="operation_id belongs to another user")
    await db.commit()
    return UsageRecordResponse(recorded=row is not None, cost_usd=cost, cost_status=cost_status)
