"""Quarantine dedupe: one row per distinct raw provider row, with sighting counts and status.

- ingestion_run_id -> first_seen_run_id, created_at -> first_seen_at
- new: last_seen_run_id, last_seen_at, seen_count, raw_hash, status, resolved_at,
  resolved_by_run_id; unique (provider_symbol, interval, source, raw_hash)
- existing exact copies (same symbol/interval/source/raw row) are merged into the earliest row,
  which keeps the first-seen run and records the last-seen run and the number of copies.

Downgrade restores the old columns but not the merged copies (seen_count records how many).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-04
"""
import hashlib
import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "quarantined_bars"
TS = sa.DateTime(timezone=True)


def _quarantine_hash(raw_timestamp, raw_values) -> str:
    """Copy of pipelines.market_data.store.quarantine_hash (migrations must not import app code)."""
    def norm(value):
        if value is None:
            return None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return repr(float(value))
        return str(value)

    payload = {"timestamp": raw_timestamp,
               "values": {k: norm(v) for k, v in (raw_values or {}).items()}}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def upgrade() -> None:
    op.drop_index("ix_quarantined_bars_ingestion_run_id", table_name=TABLE)
    with op.batch_alter_table(TABLE) as batch:
        batch.alter_column("ingestion_run_id", new_column_name="first_seen_run_id")
        batch.alter_column("created_at", new_column_name="first_seen_at")
        batch.add_column(sa.Column("last_seen_run_id", sa.Integer()))
        batch.add_column(sa.Column("last_seen_at", TS))
        batch.add_column(sa.Column("seen_count", sa.Integer()))
        batch.add_column(sa.Column("raw_hash", sa.String(64)))
        batch.add_column(sa.Column("status", sa.String(16)))
        batch.add_column(sa.Column("resolved_at", TS))
        batch.add_column(sa.Column("resolved_by_run_id", sa.Integer()))

    _merge_existing_rows()

    with op.batch_alter_table(TABLE) as batch:
        for name in ("last_seen_run_id", "last_seen_at", "seen_count", "raw_hash", "status"):
            batch.alter_column(name, nullable=False)
        batch.create_foreign_key("fk_quarantined_bars_last_seen_run_id", "ingestion_runs",
                                 ["last_seen_run_id"], ["id"])
        batch.create_foreign_key("fk_quarantined_bars_resolved_by_run_id", "ingestion_runs",
                                 ["resolved_by_run_id"], ["id"])
        batch.create_unique_constraint(
            "uq_quarantined_bars_raw", ["provider_symbol", "interval", "source", "raw_hash"]
        )
    op.create_index("ix_quarantined_bars_first_seen_run_id", TABLE, ["first_seen_run_id"])
    op.create_index("ix_quarantined_bars_status", TABLE, ["status"])


def _merge_existing_rows() -> None:
    table = sa.table(
        TABLE,
        sa.column("id", sa.Integer()),
        sa.column("provider_symbol", sa.String()),
        sa.column("interval", sa.String()),
        sa.column("source", sa.String()),
        sa.column("raw_timestamp", sa.String()),
        sa.column("raw_values", sa.JSON()),
        sa.column("first_seen_run_id", sa.Integer()),
        sa.column("first_seen_at", TS),
        sa.column("last_seen_run_id", sa.Integer()),
        sa.column("last_seen_at", TS),
        sa.column("seen_count", sa.Integer()),
        sa.column("raw_hash", sa.String()),
        sa.column("status", sa.String()),
    )
    conn = op.get_bind()
    rows = conn.execute(
        sa.select(table.c.id, table.c.provider_symbol, table.c.interval, table.c.source,
                  table.c.raw_timestamp, table.c.raw_values, table.c.first_seen_run_id,
                  table.c.first_seen_at).order_by(table.c.id)
    ).all()

    groups: dict[tuple, list] = {}
    for row in rows:
        raw_hash = _quarantine_hash(row.raw_timestamp, row.raw_values)
        groups.setdefault((row.provider_symbol, row.interval, row.source, raw_hash), []).append(row)

    for (_, _, _, raw_hash), copies in groups.items():
        keep, extra = copies[0], copies[1:]
        latest = max(copies, key=lambda r: (r.first_seen_run_id, r.id))
        conn.execute(
            table.update().where(table.c.id == keep.id).values(
                raw_hash=raw_hash,
                last_seen_run_id=latest.first_seen_run_id,
                last_seen_at=latest.first_seen_at,
                seen_count=len(copies),
                status="open",
            )
        )
        if extra:
            conn.execute(table.delete().where(table.c.id.in_([r.id for r in extra])))


def downgrade() -> None:
    op.drop_index("ix_quarantined_bars_status", table_name=TABLE)
    op.drop_index("ix_quarantined_bars_first_seen_run_id", table_name=TABLE)
    with op.batch_alter_table(TABLE) as batch:
        batch.drop_constraint("uq_quarantined_bars_raw", type_="unique")
        batch.drop_constraint("fk_quarantined_bars_resolved_by_run_id", type_="foreignkey")
        batch.drop_constraint("fk_quarantined_bars_last_seen_run_id", type_="foreignkey")
        for name in ("resolved_by_run_id", "resolved_at", "status", "raw_hash", "seen_count",
                     "last_seen_at", "last_seen_run_id"):
            batch.drop_column(name)
        batch.alter_column("first_seen_at", new_column_name="created_at")
        batch.alter_column("first_seen_run_id", new_column_name="ingestion_run_id")
    op.create_index("ix_quarantined_bars_ingestion_run_id", TABLE, ["ingestion_run_id"])
