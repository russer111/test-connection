"""Add append-only market source, observation and research evidence tables."""
from alembic import op
import sqlalchemy as sa

revision = "0027_market_research_evidence"
down_revision = "0026_portal_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_source_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("provider_id", sa.String(120), nullable=False),
        sa.Column("market_type", sa.String(24), nullable=False),
        sa.Column("upstream_ids", sa.JSON(), nullable=False),
        sa.Column("instrument_scope", sa.JSON(), nullable=False),
        sa.Column("endpoint", sa.String(2048), nullable=False),
        sa.Column("methodology_url", sa.Text(), nullable=True),
        sa.Column("terms_url", sa.Text(), nullable=True),
        sa.Column("licence_class", sa.String(40), nullable=False),
        sa.Column("declared_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("entry_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("source_id", "version", name="uq_market_source_versions_source_version"),
        sa.UniqueConstraint("source_id", "entry_hash", name="uq_market_source_versions_source_hash"),
        sa.CheckConstraint("version >= 1", name="ck_market_source_versions_positive_version"),
        sa.CheckConstraint("market_type = 'spot'", name="ck_market_source_versions_spot_only"),
    )
    op.create_index("ix_market_source_versions_source_id", "market_source_versions", ["source_id"])

    op.create_table(
        "raw_spot_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(64), nullable=False),
        sa.Column("source_id", sa.String(100), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("instrument", sa.String(40), nullable=False),
        sa.Column("market_type", sa.String(24), nullable=False),
        sa.Column("base_asset", sa.String(20), nullable=False),
        sa.Column("quote_asset", sa.String(20), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persisted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price", sa.Numeric(38, 18), nullable=False),
        sa.Column("sequence_id", sa.String(120), nullable=True),
        sa.Column("trade_id", sa.String(120), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("event_key", name="uq_raw_spot_observations_event_key"),
        sa.ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["market_source_versions.source_id", "market_source_versions.version"],
            ondelete="RESTRICT",
            name="fk_raw_spot_observations_source_version",
        ),
        sa.CheckConstraint("market_type = 'spot'", name="ck_raw_spot_observations_spot_only"),
        sa.CheckConstraint("price > 0", name="ck_raw_spot_observations_positive_price"),
        sa.CheckConstraint("revision >= 0", name="ck_raw_spot_observations_nonnegative_revision"),
    )
    op.create_index("ix_raw_spot_observations_event_time", "raw_spot_observations", ["event_time"])
    op.create_index("ix_raw_spot_observations_source_received", "raw_spot_observations", ["source_id", "received_at"])
    op.create_index("ix_raw_spot_observations_instrument_event", "raw_spot_observations", ["instrument", "event_time"])

    op.create_table(
        "market_collection_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("attempt_key", sa.String(64), nullable=False),
        sa.Column("source_id", sa.String(100), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("request_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_window_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("request_window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("gap_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reconnect_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.UniqueConstraint("attempt_key", name="uq_market_collection_attempts_attempt_key"),
        sa.ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["market_source_versions.source_id", "market_source_versions.version"],
            ondelete="RESTRICT",
            name="fk_market_collection_attempts_source_version",
        ),
        sa.CheckConstraint(
            "status IN ('success', 'partial', 'error', 'timeout', 'skipped')",
            name="ck_market_collection_attempts_status",
        ),
        sa.CheckConstraint("received_items >= 0", name="ck_market_collection_attempts_items_nonnegative"),
        sa.CheckConstraint("gap_count >= 0", name="ck_market_collection_attempts_gaps_nonnegative"),
        sa.CheckConstraint("reconnect_count >= 0", name="ck_market_collection_attempts_reconnects_nonnegative"),
    )
    op.create_index("ix_market_collection_attempts_source_id", "market_collection_attempts", ["source_id"])
    op.create_index("ix_market_collection_attempts_request_started_at", "market_collection_attempts", ["request_started_at"])

    op.create_table(
        "market_anomaly_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(64), nullable=False),
        sa.Column("anomaly_type", sa.String(80), nullable=False),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("instrument", sa.String(40), nullable=True),
        sa.Column("source_ids", sa.JSON(), nullable=False),
        sa.Column("evidence_refs", sa.JSON(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.UniqueConstraint("event_key", name="uq_market_anomaly_events_event_key"),
    )
    op.create_index("ix_market_anomaly_events_anomaly_type", "market_anomaly_events", ["anomaly_type"])
    op.create_index("ix_market_anomaly_events_observed_at", "market_anomaly_events", ["observed_at"])
    op.create_index("ix_market_anomaly_events_instrument", "market_anomaly_events", ["instrument"])

    op.create_table(
        "market_anomaly_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("anomaly_id", sa.Integer(), sa.ForeignKey("market_anomaly_events.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("verdict", sa.String(20), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewer", sa.String(80), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("evidence_refs", sa.JSON(), nullable=False),
    )
    op.create_index("ix_market_anomaly_reviews_anomaly_id", "market_anomaly_reviews", ["anomaly_id"])

    op.create_table(
        "research_evidence_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("record_key", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("topic", sa.String(160), nullable=False),
        sa.Column("claim", sa.Text(), nullable=False),
        sa.Column("evidence_grade", sa.String(20), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("conclusion", sa.Text(), nullable=False),
        sa.Column("source_refs", sa.JSON(), nullable=False),
        sa.Column("counterarguments", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entry_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("record_key", "version", name="uq_research_evidence_record_version"),
        sa.CheckConstraint("version >= 1", name="ck_research_evidence_positive_version"),
    )
    op.create_index("ix_research_evidence_records_record_key", "research_evidence_records", ["record_key"])
    op.create_index("ix_research_evidence_records_topic", "research_evidence_records", ["topic"])


def downgrade() -> None:
    op.drop_index("ix_market_collection_attempts_request_started_at", table_name="market_collection_attempts")
    op.drop_index("ix_market_collection_attempts_source_id", table_name="market_collection_attempts")
    op.drop_table("market_collection_attempts")
    op.drop_index("ix_research_evidence_records_topic", table_name="research_evidence_records")
    op.drop_index("ix_research_evidence_records_record_key", table_name="research_evidence_records")
    op.drop_table("research_evidence_records")
    op.drop_index("ix_market_anomaly_reviews_anomaly_id", table_name="market_anomaly_reviews")
    op.drop_table("market_anomaly_reviews")
    op.drop_index("ix_market_anomaly_events_instrument", table_name="market_anomaly_events")
    op.drop_index("ix_market_anomaly_events_observed_at", table_name="market_anomaly_events")
    op.drop_index("ix_market_anomaly_events_anomaly_type", table_name="market_anomaly_events")
    op.drop_table("market_anomaly_events")
    op.drop_index("ix_raw_spot_observations_instrument_event", table_name="raw_spot_observations")
    op.drop_index("ix_raw_spot_observations_source_received", table_name="raw_spot_observations")
    op.drop_index("ix_raw_spot_observations_event_time", table_name="raw_spot_observations")
    op.drop_table("raw_spot_observations")
    op.drop_index("ix_market_source_versions_source_id", table_name="market_source_versions")
    op.drop_table("market_source_versions")
