"""Database writes shared by ingestion and quarantine revalidation.

Bars are append-only (see ``write_bar``). Quarantined rows are stored once per distinct raw row:
seeing the same rejected row again updates ``last_seen_*`` and ``seen_count`` instead of adding a
copy. Resolving a quarantined row changes its ``status``; it is never deleted.
"""

import hashlib
import json
from collections.abc import Iterable
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MarketBar, QuarantinedBar
from pipelines.market_data.validation import CleanBar, RejectedBar, to_price

INTERVAL = "1d"

OPEN, RELEASED, SUPERSEDED = "open", "released", "superseded"


def content_hash(bar: CleanBar, price_adjustment: str) -> str:
    payload = "|".join(
        str(v) for v in (bar.open, bar.high, bar.low, bar.close, bar.volume, price_adjustment)
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def raw_content_hash(raw_values: dict[str, object], price_adjustment: str) -> str | None:
    """``content_hash`` of a rejected row's raw values, or None if they are not numeric."""
    try:
        prices = [to_price(float(raw_values[k])) for k in ("open", "high", "low", "close")]
        volume = raw_values.get("volume")
        volume = None if volume is None else int(float(volume))
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None
    bar = CleanBar(None, *prices, volume, "")  # type: ignore[arg-type]
    return content_hash(bar, price_adjustment)


def retract_if_same(
    current: MarketBar | None, bad: RejectedBar, price_adjustment: str
) -> bool:
    """Retract a stored bar that the provider still sends unchanged but that now fails a rule.

    The bar is kept (``is_current = False``); the provider row is quarantined by the caller
    with the reasons. A *different* invalid row does not retract the stored bar: that is a
    provider regression and stays visible in quarantine.
    """
    if current is None or not current.is_current:
        return False
    if raw_content_hash(bad.raw_values, price_adjustment) != current.content_hash:
        return False
    current.is_current = False
    return True


def quarantine_hash(raw_timestamp: str | None, raw_values: dict[str, object]) -> str:
    """Identity of a raw provider row: its timestamp and values, independent of the reasons.

    Numbers are normalised with ``repr(float(...))`` so 1000 and 1000.0 (e.g. after a JSON
    round trip through the database) hash the same. Migration 0003 contains a copy of this
    function; keep the two identical.
    """
    def norm(value: object) -> object:
        if value is None:
            return None
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return repr(float(value))
        return str(value)

    payload = {"timestamp": raw_timestamp, "values": {k: norm(v) for k, v in raw_values.items()}}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def current_bars(
    session: Session, instrument_id: int, source: str, start: date | None = None,
    end: date | None = None,
) -> dict[date, MarketBar]:
    query = select(MarketBar).where(
        MarketBar.instrument_id == instrument_id,
        MarketBar.interval == INTERVAL,
        MarketBar.source == source,
        MarketBar.is_current.is_(True),
    )
    if start is not None:
        query = query.where(MarketBar.session_date >= start)
    if end is not None:
        query = query.where(MarketBar.session_date <= end)
    return {bar.session_date: bar for bar in session.scalars(query)}


def write_bar(
    session: Session,
    *,
    instrument_id: int,
    bar: CleanBar,
    current: MarketBar | None,
    source: str,
    price_adjustment: str,
    retrieved_at: datetime,
    run_id: int,
    now: datetime,
) -> str:
    """Store one accepted bar. Returns "inserted", "revised" or "unchanged"."""
    digest = content_hash(bar, price_adjustment)
    if current is not None and current.content_hash == digest:
        return "unchanged"
    revision = 1
    if current is not None:
        current.is_current = False
        session.flush()  # release the "one current row" unique index before inserting
        revision = current.revision + 1
    session.add(
        MarketBar(
            instrument_id=instrument_id,
            interval=INTERVAL,
            session_date=bar.session_date,
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=bar.volume,
            price_adjustment=price_adjustment,
            source=source,
            source_retrieved_at=retrieved_at,
            ingested_at=now,
            ingestion_run_id=run_id,
            revision=revision,
            is_current=True,
            content_hash=digest,
        )
    )
    return "revised" if current is not None else "inserted"


def record_quarantine(
    session: Session,
    *,
    instrument_id: int,
    provider_symbol: str,
    source: str,
    bad: RejectedBar,
    retrieved_at: datetime,
    snapshot_path: str | None,
    run_id: int,
    now: datetime,
) -> str:
    """Store a rejected row once. Returns "new" or "seen" (already quarantined earlier)."""
    raw_hash = quarantine_hash(bad.raw_timestamp, bad.raw_values)
    row = session.scalar(
        select(QuarantinedBar).where(
            QuarantinedBar.provider_symbol == provider_symbol,
            QuarantinedBar.interval == INTERVAL,
            QuarantinedBar.source == source,
            QuarantinedBar.raw_hash == raw_hash,
        )
    )
    if row is not None:
        row.last_seen_run_id = run_id
        row.last_seen_at = now
        row.seen_count += 1
        row.reasons = list(bad.reasons)
        if row.status != OPEN:  # rejected again after being resolved: reopen it
            row.status, row.resolved_at, row.resolved_by_run_id = OPEN, None, None
        return "seen"
    session.add(
        QuarantinedBar(
            first_seen_run_id=run_id,
            last_seen_run_id=run_id,
            instrument_id=instrument_id,
            provider_symbol=provider_symbol,
            interval=INTERVAL,
            session_date=bad.session_date,
            raw_timestamp=bad.raw_timestamp,
            raw_values=bad.raw_values,
            raw_hash=raw_hash,
            reasons=list(bad.reasons),
            source=source,
            source_retrieved_at=retrieved_at,
            snapshot_path=snapshot_path,
            first_seen_at=now,
            last_seen_at=now,
            seen_count=1,
            status=OPEN,
        )
    )
    session.flush()  # a later row in the same batch with the same hash must find this one
    return "new"


def supersede_quarantine(
    session: Session, *, instrument_id: int, source: str, bar_dates: Iterable[date],
    run_id: int, now: datetime,
) -> int:
    """Mark open quarantined rows as superseded where a current bar now exists for that date.

    Rows seen in this run stay open: the provider is still sending them, and hiding that would
    mask a provider regression.
    """
    dates = set(bar_dates)
    count = 0
    for row in session.scalars(
        select(QuarantinedBar).where(
            QuarantinedBar.instrument_id == instrument_id,
            QuarantinedBar.source == source,
            QuarantinedBar.status == OPEN,
            QuarantinedBar.session_date.is_not(None),
            QuarantinedBar.last_seen_run_id != run_id,
        )
    ):
        if row.session_date in dates:
            row.status, row.resolved_at, row.resolved_by_run_id = SUPERSEDED, now, run_id
            count += 1
    return count
