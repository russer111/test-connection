"""Bind collection-attempt idempotency keys to canonical attempt content."""

from datetime import UTC
import hashlib
import json

from alembic import op
import sqlalchemy as sa


revision = "0033_collection_attempt_hash"
down_revision = "0032_btc_run_obs_link"
branch_labels = None
depends_on = None


def _utc_iso(value):
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=UTC)
    else:
        value = value.astimezone(UTC)
    return value.isoformat()


def _digest(value):
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def upgrade() -> None:
    op.add_column(
        "market_collection_attempts",
        sa.Column("attempt_hash", sa.String(length=64), nullable=True),
    )
    attempts = sa.table(
        "market_collection_attempts",
        sa.column("id", sa.Integer()),
        sa.column("source_id", sa.String()),
        sa.column("source_version", sa.Integer()),
        sa.column("status", sa.String()),
        sa.column("request_started_at", sa.DateTime(timezone=True)),
        sa.column("completed_at", sa.DateTime(timezone=True)),
        sa.column("request_window_start", sa.DateTime(timezone=True)),
        sa.column("request_window_end", sa.DateTime(timezone=True)),
        sa.column("received_items", sa.Integer()),
        sa.column("gap_count", sa.Integer()),
        sa.column("reconnect_count", sa.Integer()),
        sa.column("http_status", sa.Integer()),
        sa.column("error_code", sa.String()),
        sa.column("details", sa.JSON()),
        sa.column("attempt_hash", sa.String()),
    )
    connection = op.get_bind()
    rows = connection.execute(sa.select(attempts)).mappings().all()
    for row in rows:
        identity = {
            "source_id": row["source_id"],
            "source_version": row["source_version"],
            "status": row["status"],
            "request_started_at": _utc_iso(row["request_started_at"]),
            "completed_at": _utc_iso(row["completed_at"]),
            "request_window_start": (
                _utc_iso(row["request_window_start"]) if row["request_window_start"] else None
            ),
            "request_window_end": (
                _utc_iso(row["request_window_end"]) if row["request_window_end"] else None
            ),
            "received_items": row["received_items"],
            "gap_count": row["gap_count"],
            "reconnect_count": row["reconnect_count"],
            "http_status": row["http_status"],
            "error_code": row["error_code"],
            "details": row["details"],
        }
        connection.execute(
            attempts.update().where(attempts.c.id == row["id"]).values(
                attempt_hash=_digest(identity)
            )
        )
    op.alter_column(
        "market_collection_attempts",
        "attempt_hash",
        existing_type=sa.String(length=64),
        nullable=False,
    )


def downgrade() -> None:
    op.drop_column("market_collection_attempts", "attempt_hash")
