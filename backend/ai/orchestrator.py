import asyncio
import contextlib
import email.utils
import inspect
import logging
import random
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import openai
from fastapi import HTTPException
from sqlalchemy import Date, DateTime, bindparam, text

from backend.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    content: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    # Accounting metadata (Batch 4C): one operation id per logical call_llm
    # invocation; attempt_index is the provider attempt that produced this reply.
    operation_id: str = ""
    attempt_index: int = 1
    # known | unknown  (unknown = provider returned no usage metadata)
    usage_status: str = "known"
    # estimated | unknown | zero_known  (unknown = model has no documented price)
    cost_status: str = "estimated"


class Orchestrator:
    """Single entry point for all LLM calls. No feature module should import OpenRouter directly."""

    def __init__(self):
        self._client = None

    def _get_client(self):
        if self._client is None:
            self._client = openai.AsyncOpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=settings.openrouter_api_key,
                timeout=openai.Timeout(
                    timeout=float(settings.llm_request_timeout_s),
                    connect=float(settings.llm_connect_timeout_s),
                ),
                max_retries=0,  # retry ownership lives in call_llm
                default_headers={
                    "HTTP-Referer": settings.openrouter_site_url,
                    "X-Title": settings.openrouter_app_name,
                },
            )
        return self._client

    def _classify_error(self, err: Exception) -> tuple[str, int | None, float | None, bool]:
        """Return (kind, status_code, retry_after_seconds, retry_after_valid)."""
        if isinstance(err, asyncio.CancelledError):
            return ("cancelled", None, None, False)
        status = getattr(err, "status_code", None)
        headers = getattr(getattr(err, "response", None), "headers", None) or {}
        retry_after, retry_after_valid = self._parse_retry_after(headers.get("retry-after") if hasattr(headers, "get") else None)
        if isinstance(err, openai.AuthenticationError) or status in (401, 403):
            return ("auth", status or 401, retry_after, retry_after_valid)
        if isinstance(err, openai.BadRequestError) or status == 400:
            return ("invalid_request", 400, retry_after, retry_after_valid)
        if status == 402:
            return ("quota", 402, retry_after, retry_after_valid)
        if isinstance(err, openai.RateLimitError) or status == 429:
            return ("rate_limit", 429, retry_after, retry_after_valid)
        if isinstance(err, (openai.APITimeoutError, TimeoutError)):
            return ("timeout", status, retry_after, retry_after_valid)
        if isinstance(err, openai.APIConnectionError):
            return ("connection", status, retry_after, retry_after_valid)
        if status in (500, 502, 503, 504):
            return ("transient_server", status, retry_after, retry_after_valid)
        if isinstance(err, openai.APIStatusError) or (isinstance(status, int) and status >= 500):
            return ("server_error", status, retry_after, retry_after_valid)
        if isinstance(status, int) and 400 <= status < 500:
            return ("client_error", status, retry_after, retry_after_valid)
        return ("unknown", status, retry_after, retry_after_valid)

    def _parse_retry_after(self, value: object) -> tuple[float | None, bool]:
        """Return (seconds, valid). valid=False means malformed/unparseable/negative."""
        if value is None:
            return None, False
        if isinstance(value, (int, float)):
            seconds = float(value)
        else:
            text = str(value).strip()
            if not text:
                return None, False
            try:
                seconds = float(text)
            except ValueError:
                try:
                    dt = email.utils.parsedate_to_datetime(text)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    seconds = (dt - datetime.now(timezone.utc)).total_seconds()
                except Exception:
                    return None, False
        if seconds < 0:
            # Past date / already-elapsed delay: valid, no wait needed.
            return 0.0, True
        return seconds, True

    def _should_retry(self, kind: str) -> bool:
        return kind in {"timeout", "connection", "rate_limit", "transient_server"}

    def _backoff_seconds(self, attempt: int) -> float:
        # attempt is 1-based number of the failed attempt.
        base = min(0.5 * (2 ** (attempt - 1)), 4.0)
        jitter = random.uniform(0.0, 0.25)
        return min(base + jitter, 10.0)

    async def _reserve_daily_quota(self, user_id: uuid.UUID) -> int:
        """Atomically reserve one daily LLM request slot before provider call.

        Uses a dedicated counter row (llm_daily_usage) updated in its own committed
        transaction so the slot is reserved before any external provider wait.
        Existing-day rows are seeded from llm_usage_log when missing to preserve
        pre-migration usage. Retries inside call_llm do not reserve extra slots.
        """
        from backend.database import async_session

        limit = int(settings.llm_daily_call_limit)
        uid = str(user_id)
        today = datetime.now(timezone.utc).date()
        start = datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        now = datetime.now(timezone.utc)
        row_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"llm-daily-usage:{uid}:{today.isoformat()}"))

        async with async_session() as db:
            bind = db.get_bind() if hasattr(db, "get_bind") else getattr(db, "bind", None)
            dialect = bind.dialect.name if bind is not None and hasattr(bind, "dialect") else "sqlite"
            # Seed counter from existing usage log when row is absent (migration/legacy day).
            if dialect == "postgresql":
                seed_sql = text(
                    """
                    INSERT INTO llm_daily_usage (id, user_id, usage_date, request_count, updated_at)
                    SELECT CAST(:id AS varchar), CAST(:uid AS varchar), CAST(:day AS date), COUNT(DISTINCT COALESCE(operation_id, 'legacy:' || id)), CAST(:now AS timestamptz)
                    FROM llm_usage_log
                    WHERE user_id = CAST(:uid AS varchar) AND created_at >= CAST(:start AS timestamptz) AND created_at < CAST(:end AS timestamptz)
                    ON CONFLICT DO NOTHING
                    """
                ).bindparams(
                    bindparam("day", type_=Date()),
                    bindparam("start", type_=DateTime(timezone=True)),
                    bindparam("end", type_=DateTime(timezone=True)),
                    bindparam("now", type_=DateTime(timezone=True)),
                )
                update_sql = text(
                    """
                    UPDATE llm_daily_usage
                    SET request_count = request_count + 1, updated_at = CAST(:now AS timestamptz)
                    WHERE user_id = CAST(:uid AS varchar) AND usage_date = CAST(:day AS date) AND request_count < :limit
                    RETURNING request_count
                    """
                ).bindparams(
                    bindparam("day", type_=Date()),
                    bindparam("now", type_=DateTime(timezone=True)),
                )
                params = {"id": row_id, "uid": uid, "day": today, "start": start, "end": end, "now": now, "limit": limit}
            else:
                # SQLite: pass ISO strings to avoid Python 3.12 sqlite3 default date/datetime adapter deprecation.
                # Compare via sqlite datetime()/date() to tolerate stored format differences.
                seed_sql = text(
                    """
                    INSERT OR IGNORE INTO llm_daily_usage (id, user_id, usage_date, request_count, updated_at)
                    SELECT :id, :uid, :day, COUNT(DISTINCT COALESCE(operation_id, 'legacy:' || id)), :now
                    FROM llm_usage_log
                    WHERE user_id = :uid AND datetime(created_at) >= datetime(:start) AND datetime(created_at) < datetime(:end)
                    """
                )
                update_sql = text(
                    """
                    UPDATE llm_daily_usage
                    SET request_count = request_count + 1, updated_at = :now
                    WHERE user_id = :uid AND date(usage_date) = date(:day) AND request_count < :limit
                    RETURNING request_count
                    """
                )
                params = {
                    "id": row_id,
                    "uid": uid,
                    "day": today.isoformat(),
                    "start": start.strftime("%Y-%m-%d %H:%M:%S"),
                    "end": end.strftime("%Y-%m-%d %H:%M:%S"),
                    "now": now.strftime("%Y-%m-%d %H:%M:%S"),
                    "limit": limit,
                }
            await db.execute(seed_sql, params)
            result = await db.execute(update_sql, params)
            new_count = result.scalar_one_or_none()
            if new_count is None:
                await db.rollback()
                raise HTTPException(429, "Daily LLM limit reached. Please try again tomorrow.")
            await db.commit()
            return int(new_count)

    async def _persist_attempt(
        self,
        *,
        operation_id: str,
        attempt: int,
        feature: str,
        model: str,
        user_id: uuid.UUID,
        outcome: str,
        resp: "LLMResponse | None" = None,
    ) -> None:
        """Best-effort trace of ONE actually dispatched provider attempt.

        Success rows carry provider usage; failed rows are explicitly unknown
        (zero tokens/cost is a status, not a fabricated charge). Accounting
        errors never mask the provider outcome.
        """
        try:
            from backend.database import async_session
            from backend.services.usage import record_usage

            if resp is not None:
                tokens_in, tokens_out = resp.tokens_in, resp.tokens_out
                cost, usage_status, cost_status = resp.cost_usd, resp.usage_status, resp.cost_status
            else:
                tokens_in = tokens_out = 0
                cost = 0.0
                usage_status = cost_status = "unknown"
            async with async_session() as db:
                await record_usage(
                    db,
                    user_id=str(user_id),
                    feature=feature,
                    model=model,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_usd=cost,
                    operation_id=operation_id,
                    attempt_index=attempt,
                    usage_status=usage_status,
                    cost_status=cost_status,
                    outcome=outcome,
                )
                await db.commit()
        except Exception:  # noqa: BLE001 - accounting must never break the AI call
            logger.warning("usage accounting failed for operation=%s attempt=%s outcome=%s", operation_id, attempt, outcome, exc_info=True)

    async def admit(self, user_id: uuid.UUID) -> int:
        """Public daily-quota admission (cross-runtime voice path, Batch 4C)."""
        return await self._reserve_daily_quota(user_id)

    def daily_limit(self) -> int:
        return int(settings.llm_daily_call_limit)

    def estimate_cost(self, model: str, tokens_in: int, tokens_out: int) -> float:
        return self._estimate_cost_usd(model, tokens_in, tokens_out)

    async def call_llm(
        self,
        feature: str,
        prompt: str,
        user_id: uuid.UUID,
        model_override: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Call LLM through OpenRouter. Callers persist usage via the returned metadata."""
        await self._reserve_daily_quota(user_id)

        model = model_override or self._default_model(feature)
        client = self._get_client()
        temp = self._default_temperature(feature) if temperature is None else temperature
        tokens_limit = self._default_max_tokens(feature) if max_tokens is None else max_tokens
        operation_id = str(uuid.uuid4())

        deadline = time.monotonic() + float(settings.llm_total_budget_s)
        max_attempts = max(1, int(settings.llm_max_provider_attempts))
        last_err: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                # Async client: cancellation propagates; SDK timeout enforces per-request bound.
                # Accept sync fake clients in tests for backward compatibility.
                raw = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temp,
                    max_tokens=tokens_limit,
                    timeout=min(float(settings.llm_request_timeout_s), remaining),
                )
                if inspect.isawaitable(raw):
                    response = await asyncio.wait_for(raw, timeout=remaining)
                else:
                    response = raw
                choice = response.choices[0]
                usage = response.usage

                def _valid(v: object) -> bool:
                    return isinstance(v, int) and not isinstance(v, bool) and v >= 0

                raw_in = getattr(usage, "prompt_tokens", None) if usage is not None else None
                raw_out = getattr(usage, "completion_tokens", None) if usage is not None else None
                tokens_known = _valid(raw_in) and _valid(raw_out)
                tokens_in = int(raw_in) if tokens_known else 0
                tokens_out = int(raw_out) if tokens_known else 0
                cost_usd = self._estimate_cost_usd(model, tokens_in, tokens_out) if tokens_known else 0.0
                if not tokens_known:
                    # Missing/partial/invalid provider metadata: never claim a real zero.
                    usage_status, cost_status = "unknown", "unknown"
                elif model not in settings.llm_pricing:
                    usage_status, cost_status = "known", "unknown"
                elif tokens_in == 0 and tokens_out == 0:
                    usage_status, cost_status = "known", "zero_known"
                else:
                    usage_status, cost_status = "known", "estimated"
                resp_obj = LLMResponse(
                    content=choice.message.content or "",
                    model=model,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_usd=cost_usd,
                    operation_id=operation_id,
                    attempt_index=attempt,
                    usage_status=usage_status,
                    cost_status=cost_status,
                )
                await self._persist_attempt(
                    operation_id=operation_id, attempt=attempt, feature=feature,
                    model=model, user_id=user_id, outcome="success", resp=resp_obj,
                )
                return resp_obj
            except asyncio.CancelledError:
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.shield(self._persist_attempt(
                        operation_id=operation_id, attempt=attempt, feature=feature,
                        model=model, user_id=user_id, outcome="cancelled",
                    ))
                raise
            except Exception as err:  # noqa: BLE001 - provider boundary
                last_err = err
                kind, _status, retry_after, retry_after_valid = self._classify_error(err)
                if kind == "cancelled":
                    raise
                if kind == "timeout":
                    outcome = "timeout"
                elif kind == "unknown":
                    outcome = "malformed"
                elif self._should_retry(kind):
                    outcome = "retryable_failure"
                else:
                    outcome = "non_retryable_failure"
                await self._persist_attempt(
                    operation_id=operation_id, attempt=attempt, feature=feature,
                    model=model, user_id=user_id, outcome=outcome,
                )
                if attempt >= max_attempts or not self._should_retry(kind):
                    raise
                remaining = deadline - time.monotonic()
                if retry_after_valid and retry_after is not None:
                    # Respect valid server-requested delay; never shorten it.
                    if retry_after > float(settings.llm_retry_after_max_s) or retry_after > remaining:
                        raise
                    delay = retry_after
                else:
                    delay = self._backoff_seconds(attempt)
                    if delay > remaining:
                        raise
                await asyncio.sleep(delay)

        if last_err is not None:
            raise last_err
        raise TimeoutError("LLM provider deadline exceeded")

    def _estimate_cost_usd(self, model: str, tokens_in: int, tokens_out: int) -> float:
        """Approximate the USD cost of a call from per-model token prices.

        Uses `llm_pricing` from settings (approximate rates — see P7-0). When the
        model isn't in the table, returns 0.0 (no known price) rather than guessing a
        wrong price that could overcharge. This keeps the metering mechanism working
        while flagging unconfigured models for Phase 7 reconciliation.
        """
        pricing = settings.llm_pricing.get(model)
        if not pricing:
            return 0.0
        input_cost = (tokens_in / 1_000_000) * pricing["input_per_1m"]
        output_cost = (tokens_out / 1_000_000) * pricing["output_per_1m"]
        return round(input_cost + output_cost, 6)

    def _default_model(self, feature: str) -> str:
        """Default model per feature. Configurable — revisit with real usage data."""
        defaults = {
            "gap_analysis": "openai/gpt-4o-mini",
            "roadmap": "openai/gpt-4o-mini",
            "challenge_generation": "openai/gpt-4o-mini",
            "mock_interview": "openai/gpt-4o",
            "communication_feedback": "openai/gpt-4o-mini",
            "resume_parsing": "openai/gpt-4o-mini",
            "resume_analysis": "openai/gpt-4o-mini",
            "mentor_chat": "openai/gpt-4o-mini",
        }
        return defaults.get(feature, "openai/gpt-4o-mini")

    def _default_max_tokens(self, feature: str) -> int:
        """Max output tokens per feature (cost guard).

        Defaults to a small cap unless a feature needs longer output. Without
        this, the OpenAI client requests the model server default (up to 16k),
        which both wastes budget and can exceed the account balance (402).
        """
        defaults = {
            "gap_analysis": 600,
            "roadmap": 1200,
            "challenge_generation": 800,
            "mock_interview": 400,
            "communication_feedback": 1200,
            "resume_parsing": 1200,
            "resume_analysis": 1200,
            "mentor_chat": 300,
        }
        return defaults.get(feature, 1000)

    def _default_temperature(self, feature: str) -> float:
        """Temperature per feature. Skill-gap reasoning is judged/reasoned text that
        should be repeatable; the deterministic pass already establishes what is
        evidenced, so the LLM only does a stable severity/depth judgment here. Lower
        temperature reduces run-to-run reason drift for the same input (RULES §4).
        gap_analysis uses 0.0 for maximum determinism in depth judgments."""
        defaults = {
            "gap_analysis": 0.0,
            "roadmap": 0.4,
            "challenge_generation": 0.6,
            "mock_interview": 0.7,
            "communication_feedback": 0.4,
            "resume_parsing": 0.1,
            "resume_analysis": 0.2,
            "mentor_chat": 0.4,
        }
        return defaults.get(feature, 0.5)


orchestrator = Orchestrator()
