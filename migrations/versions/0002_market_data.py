"""Market data: instruments, market_bars, ingestion_runs, quarantined_bars.

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-29
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BIGINT_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
PRICE = sa.Numeric(20, 4)
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "instruments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("exchange", sa.String(8), nullable=False),
        sa.Column("instrument_type", sa.String(16), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("sector", sa.String(100)),
        sa.Column("isin", sa.String(12)),
        sa.Column("active_from", sa.Date()),
        sa.Column("active_to", sa.Date()),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
        sa.UniqueConstraint("symbol", "exchange", name="uq_instruments_symbol_exchange"),
    )

    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pipeline", sa.String(64), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", TS, nullable=False),
        sa.Column("finished_at", TS),
        sa.Column("parameters", JSON_TYPE, nullable=False),
        sa.Column("summary", JSON_TYPE),
        sa.Column("error", sa.Text()),
    )

    op.create_table(
        "market_bars",
        sa.Column("id", BIGINT_PK, primary_key=True),
        sa.Column("instrument_id", sa.Integer(), sa.ForeignKey("instruments.id"), nullable=False),
        sa.Column("interval", sa.String(8), nullable=False),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("open", PRICE, nullable=False),
        sa.Column("high", PRICE, nullable=False),
        sa.Column("low", PRICE, nullable=False),
        sa.Column("close", PRICE, nullable=False),
        sa.Column("volume", sa.BigInteger()),
        sa.Column("price_adjustment", sa.String(32), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("source_retrieved_at", TS, nullable=False),
        sa.Column("ingested_at", TS, nullable=False),
        sa.Column(
            "ingestion_run_id", sa.Integer(), sa.ForeignKey("ingestion_runs.id"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint(
            "instrument_id", "interval", "session_date", "source", "revision",
            name="uq_market_bars_revision",
        ),
    )
    op.create_index("ix_market_bars_instrument_id", "market_bars", ["instrument_id"])
    op.create_index("ix_market_bars_ingestion_run_id", "market_bars", ["ingestion_run_id"])
    op.create_index(
        "uq_market_bars_current",
        "market_bars",
        ["instrument_id", "interval", "session_date", "source"],
        unique=True,
        postgresql_where=sa.text("is_current"),
        sqlite_where=sa.text("is_current"),
    )

    op.create_table(
        "quarantined_bars",
        sa.Column("id", BIGINT_PK, primary_key=True),
        sa.Column(
            "ingestion_run_id", sa.Integer(), sa.ForeignKey("ingestion_runs.id"), nullable=False
        ),
        sa.Column("instrument_id", sa.Integer(), sa.ForeignKey("instruments.id")),
        sa.Column("provider_symbol", sa.String(32), nullable=False),
        sa.Column("interval", sa.String(8), nullable=False),
        sa.Column("session_date", sa.Date()),
        sa.Column("raw_timestamp", sa.String(64)),
        sa.Column("raw_values", JSON_TYPE, nullable=False),
        sa.Column("reasons", JSON_TYPE, nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("source_retrieved_at", TS, nullable=False),
        sa.Column("snapshot_path", sa.String(500)),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index(
        "ix_quarantined_bars_ingestion_run_id", "quarantined_bars", ["ingestion_run_id"]
    )
    op.create_index("ix_quarantined_bars_instrument_id", "quarantined_bars", ["instrument_id"])


def downgrade() -> None:
    op.drop_table("quarantined_bars")
    op.drop_index("uq_market_bars_current", table_name="market_bars")
    op.drop_table("market_bars")
    op.drop_table("ingestion_runs")
    op.drop_table("instruments")
