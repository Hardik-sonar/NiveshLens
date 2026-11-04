"""Migration 0003 merges existing duplicate quarantine rows. SYNTHETIC rows only."""

from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy import create_engine

from pipelines.market_data.store import quarantine_hash

T1 = datetime(2024, 1, 8, 13, 0, tzinfo=UTC)
T2 = datetime(2024, 1, 9, 13, 0, tzinfo=UTC)
RAW_TS = "2024-01-06 00:00:00+05:30"
RAW = {"open": 100.0, "high": 110.0, "low": 90.0, "close": 101.0, "volume": 1000}

runs = sa.table("ingestion_runs", sa.column("id"), sa.column("pipeline"), sa.column("source"),
                sa.column("status"), sa.column("started_at"), sa.column("parameters", sa.JSON))
old_quarantine = sa.table(
    "quarantined_bars", sa.column("ingestion_run_id"), sa.column("provider_symbol"),
    sa.column("interval"), sa.column("session_date", sa.Date), sa.column("raw_timestamp"),
    sa.column("raw_values", sa.JSON), sa.column("reasons", sa.JSON), sa.column("source"),
    sa.column("source_retrieved_at"), sa.column("created_at"),
)


def _row(run_id, created_at, raw_values, symbol="AAA.NS"):
    return {"ingestion_run_id": run_id, "provider_symbol": symbol, "interval": "1d",
            "session_date": datetime(2024, 1, 6).date(), "raw_timestamp": RAW_TS,
            "raw_values": raw_values, "reasons": ["weekend_session"], "source": "yfinance",
            "source_retrieved_at": created_at, "created_at": created_at}


def test_merges_duplicate_quarantine_rows(tmp_path, migrate_to):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    migrate_to(url, "0002")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(runs.insert(), [
            {"id": i, "pipeline": "t", "source": "yfinance", "status": "succeeded",
             "started_at": T1, "parameters": {}} for i in (1, 2)
        ])
        conn.execute(old_quarantine.insert(), [
            _row(1, T1, RAW),
            _row(2, T2, {**RAW, "volume": 1000.0}),  # same row after a JSON round trip
            _row(2, T2, RAW, symbol="BBB.NS"),  # different instrument: kept separately
        ])

    migrate_to(url, "head")

    with engine.connect() as conn:
        rows = conn.execute(sa.text(
            "SELECT provider_symbol, first_seen_run_id, last_seen_run_id, seen_count, status, "
            "raw_hash FROM quarantined_bars ORDER BY provider_symbol")).all()
    engine.dispose()

    assert [(r.provider_symbol, r.first_seen_run_id, r.last_seen_run_id, r.seen_count, r.status)
            for r in rows] == [("AAA.NS", 1, 2, 2, "open"), ("BBB.NS", 2, 2, 1, "open")]
    # The migration's copy of the hash matches the pipeline's, so later runs find these rows.
    assert rows[0].raw_hash == quarantine_hash(RAW_TS, RAW)


def test_quarantine_hash_ignores_int_float_differences():
    assert quarantine_hash(RAW_TS, {"volume": 1000}) == quarantine_hash(RAW_TS, {"volume": 1000.0})
    assert quarantine_hash(RAW_TS, {"volume": 1000}) != quarantine_hash(RAW_TS, {"volume": 1001})
