"""Durable, concurrency-safe AI Hub usage ledger (PostgreSQL/SQLite)."""
from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, Integer, String, UniqueConstraint, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from bot.ai_hub import UsageSnapshot
from bot.storage import Base


class AIUsageDailyBucket(Base):
    __tablename__ = "ai_usage_daily_buckets"

    principal_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AIUsageRequest(Base):
    __tablename__ = "ai_usage_requests"
    __table_args__ = (
        UniqueConstraint("principal_id", "request_id", name="uq_ai_usage_principal_request"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    principal_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SQLAlchemyUsageLedger:
    """Persistent quota ledger. Failed/uncertain provider calls remain charged to quota."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def reserve_request(
        self, *, principal_id: str, day: date, request_id: str, daily_limit: int
    ) -> bool:
        principal = principal_id.strip()
        key = request_id.strip()
        if not principal or len(principal) > 128 or not key or len(key) > 128:
            raise ValueError("principal_id and request_id must contain 1..128 characters")
        if daily_limit < 1:
            raise ValueError("daily_limit must be positive")
        now = datetime.now(UTC)
        async with self._sessions() as session:
            try:
                async with session.begin():
                    dialect = session.bind.dialect.name
                    values = {
                        "principal_id": principal,
                        "usage_date": day,
                        "request_count": 0,
                        "total_tokens": 0,
                        "updated_at": now,
                    }
                    if dialect == "postgresql":
                        statement = pg_insert(AIUsageDailyBucket).values(**values).on_conflict_do_nothing(
                            index_elements=["principal_id", "usage_date"]
                        )
                    elif dialect == "sqlite":
                        statement = sqlite_insert(AIUsageDailyBucket).values(**values).on_conflict_do_nothing(
                            index_elements=["principal_id", "usage_date"]
                        )
                    else:
                        raise RuntimeError(f"Unsupported AI usage ledger dialect: {dialect}")
                    await session.execute(statement)
                    reserved = await session.scalar(
                        update(AIUsageDailyBucket)
                        .where(
                            AIUsageDailyBucket.principal_id == principal,
                            AIUsageDailyBucket.usage_date == day,
                            AIUsageDailyBucket.request_count < daily_limit,
                        )
                        .values(
                            request_count=AIUsageDailyBucket.request_count + 1,
                            updated_at=now,
                        )
                        .returning(AIUsageDailyBucket.request_count)
                    )
                    if reserved is None:
                        return False
                    session.add(
                        AIUsageRequest(
                            principal_id=principal,
                            request_id=key,
                            usage_date=day,
                            status="reserved",
                            total_tokens=0,
                            reserved_at=now,
                        )
                    )
                    await session.flush()
                return True
            except Exception as exc:
                from sqlalchemy.exc import IntegrityError
                if isinstance(exc, IntegrityError):
                    return False
                raise

    async def settle_request(
        self, *, principal_id: str, day: date, request_id: str, total_tokens: int
    ) -> None:
        if total_tokens < 0:
            raise ValueError("total_tokens cannot be negative")
        now = datetime.now(UTC)
        async with self._sessions() as session:
            async with session.begin():
                request = await session.scalar(
                    select(AIUsageRequest)
                    .where(
                        AIUsageRequest.principal_id == principal_id,
                        AIUsageRequest.request_id == request_id,
                    )
                    .with_for_update()
                )
                if request is None or request.usage_date != day:
                    raise ValueError("usage request was not reserved")
                if request.status == "settled":
                    if request.total_tokens != total_tokens:
                        raise ValueError("usage request was settled with different token count")
                    return
                if request.status != "reserved":
                    raise ValueError("usage request is not settleable")
                request.status = "settled"
                request.total_tokens = total_tokens
                request.settled_at = now
                await session.execute(
                    update(AIUsageDailyBucket)
                    .where(
                        AIUsageDailyBucket.principal_id == principal_id,
                        AIUsageDailyBucket.usage_date == day,
                    )
                    .values(
                        total_tokens=AIUsageDailyBucket.total_tokens + total_tokens,
                        updated_at=now,
                    )
                )

    async def release_request(
        self, *, principal_id: str, day: date, request_id: str
    ) -> None:
        """Mark failed without freeing quota or idempotency key (provider outcome may be uncertain)."""
        now = datetime.now(UTC)
        async with self._sessions() as session:
            async with session.begin():
                request = await session.scalar(
                    select(AIUsageRequest)
                    .where(
                        AIUsageRequest.principal_id == principal_id,
                        AIUsageRequest.request_id == request_id,
                    )
                    .with_for_update()
                )
                if request is None or request.usage_date != day:
                    return
                if request.status == "reserved":
                    request.status = "failed"
                    request.last_error_at = now

    async def snapshot(self, *, principal_id: str, day: date) -> UsageSnapshot:
        async with self._sessions() as session:
            bucket = await session.get(AIUsageDailyBucket, (principal_id, day))
            return UsageSnapshot(
                request_count=bucket.request_count if bucket else 0,
                total_tokens=bucket.total_tokens if bucket else 0,
            )
