"""Market data tables: instruments, daily bars, ingestion runs and quarantined rows.

History is append-only. A bar that a provider later revises is stored as a new revision and the
previous row is marked ``is_current = False``; nothing is updated in place except that flag.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# BIGINT primary keys do not autoincrement on SQLite (used in tests); fall back to INTEGER there.
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")
JSONType = JSON().with_variant(JSONB(), "postgresql")
# Four decimal places: NSE prices tick in paise, and split-adjusted values need a little more.
Price = Numeric(20, 4)


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (
        UniqueConstraint("symbol", "exchange", name="uq_instruments_symbol_exchange"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32))
    exchange: Mapped[str] = mapped_column(String(8))
    instrument_type: Mapped[str] = mapped_column(String(16))  # "equity" | "index"
    name: Mapped[str] = mapped_column(String(200))
    sector: Mapped[str | None] = mapped_column(String(100))
    isin: Mapped[str | None] = mapped_column(String(12))
    # First date the instrument traded (e.g. listing date); not the start of our history.
    active_from: Mapped[date | None] = mapped_column(Date)
    active_to: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pipeline: Mapped[str] = mapped_column(String(64))  # e.g. "market_data.daily"
    source: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))  # running | succeeded | partial | failed
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONType)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    error: Mapped[str | None] = mapped_column(Text)


class MarketBar(Base):
    __tablename__ = "market_bars"
    __table_args__ = (
        UniqueConstraint(
            "instrument_id", "interval", "session_date", "source", "revision",
            name="uq_market_bars_revision",
        ),
        # At most one current row per instrument/interval/session/source.
        Index(
            "uq_market_bars_current",
            "instrument_id", "interval", "session_date", "source",
            unique=True,
            postgresql_where=text("is_current"),
            sqlite_where=text("is_current"),
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id"), index=True)
    interval: Mapped[str] = mapped_column(String(8))  # "1d"
    # Exchange-local (Asia/Kolkata) trading date of the session.
    session_date: Mapped[date] = mapped_column(Date)
    open: Mapped[Decimal] = mapped_column(Price)
    high: Mapped[Decimal] = mapped_column(Price)
    low: Mapped[Decimal] = mapped_column(Price)
    close: Mapped[Decimal] = mapped_column(Price)
    volume: Mapped[int | None] = mapped_column(BigInteger)
    # How the provider adjusted these prices, e.g. "split_adjusted" (see docs/data_sources.md).
    price_adjustment: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(32))
    source_retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingestion_run_id: Mapped[int] = mapped_column(ForeignKey("ingestion_runs.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean)
    # SHA-256 of the normalised values; used to detect provider revisions.
    content_hash: Mapped[str] = mapped_column(String(64))


class QuarantinedBar(Base):
    """A provider row that failed validation, kept as received with the reasons it failed.

    Stored once per distinct raw row (``raw_hash``); later sightings update the ``last_seen_*``
    fields and ``seen_count``. ``status`` is ``open``, ``released`` (it later passed validation
    and was stored as a bar) or ``superseded`` (a valid bar for that session arrived).
    """

    __tablename__ = "quarantined_bars"
    __table_args__ = (
        UniqueConstraint(
            "provider_symbol", "interval", "source", "raw_hash", name="uq_quarantined_bars_raw"
        ),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True)
    first_seen_run_id: Mapped[int] = mapped_column(ForeignKey("ingestion_runs.id"), index=True)
    last_seen_run_id: Mapped[int] = mapped_column(ForeignKey("ingestion_runs.id"))
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id"), index=True)
    provider_symbol: Mapped[str] = mapped_column(String(32))
    interval: Mapped[str] = mapped_column(String(8))
    session_date: Mapped[date | None] = mapped_column(Date)
    raw_timestamp: Mapped[str | None] = mapped_column(String(64))
    raw_values: Mapped[dict[str, Any]] = mapped_column(JSONType)
    raw_hash: Mapped[str] = mapped_column(String(64))
    reasons: Mapped[list[str]] = mapped_column(JSONType)  # from the latest validation
    source: Mapped[str] = mapped_column(String(32))
    source_retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot_path: Mapped[str | None] = mapped_column(String(500))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    seen_count: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_run_id: Mapped[int | None] = mapped_column(ForeignKey("ingestion_runs.id"))
