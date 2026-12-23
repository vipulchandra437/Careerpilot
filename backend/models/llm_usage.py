import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class LLMUsageLog(Base):
    __tablename__ = "llm_usage_log"
    __table_args__ = (
        # Idempotency key: one row per (logical operation, provider attempt).
        UniqueConstraint("operation_id", "attempt_index", name="uq_llm_usage_operation_attempt"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    feature: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    tokens_in: Mapped[int] = mapped_column(Integer, nullable=False)
    tokens_out: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    # Batch 4C accounting metadata. Nullable: historical rows keep NULL and are
    # treated as legacy (ambiguous), never silently as a known true zero.
    operation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    attempt_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # known | unknown
    usage_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # estimated | unknown | zero_known
    cost_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Provider name (voice chain); NULL = backend OpenRouter path or legacy row.
    provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # success | retryable_failure | non_retryable_failure | timeout | cancelled | malformed
    outcome: Mapped[str | None] = mapped_column(String(30), nullable=True)


class LLMDailyUsage(Base):
    __tablename__ = "llm_daily_usage"
    __table_args__ = (UniqueConstraint("user_id", "usage_date", name="uq_llm_daily_usage_user_date"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class LLMOperationAdmission(Base):
    """Durable record of one admitted logical AI operation (Batch 4C closure).

    The operation id returned to the caller is this row's id, so usage can only be
    recorded for an operation that was actually admitted, by its owner, on the
    admission's UTC day. `consumed_at` makes finalization single-use (exact replay
    stays idempotent; conflicting replay is rejected).
    """
    __tablename__ = "llm_operation_admissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
