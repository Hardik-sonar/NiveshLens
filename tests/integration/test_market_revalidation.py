"""revalidate-quarantine against a migrated SQLite database. All bars are SYNTHETIC test data."""

from datetime import UTC, date, datetime

from sqlalchemy import func, select

from app.db.models import IngestionRun, MarketBar, QuarantinedBar
from pipelines.market_data.calendar import TradingCalendar, YearCalendar
from pipelines.market_data.ingest import run_ingestion
from pipelines.market_data.providers.base import ProviderResponse
from pipelines.market_data.revalidate import revalidate_quarantine
from pipelines.market_data.snapshots import SnapshotStore
from pipelines.market_data.universe import UniverseInstrument

NOW = datetime(2024, 1, 8, 13, 0, tzinfo=UTC)  # Monday 18:30 IST
AAA = UniverseInstrument("AAA", "NSE", "equity", "AAA (synthetic)", "AAA.NS", sector="Test")
SATURDAY, BAD_DAY = date(2024, 1, 6), date(2024, 1, 3)
NO_CALENDAR = TradingCalendar()
# SYNTHETIC calendar that lists the Saturday as a special session.
WITH_SPECIAL = TradingCalendar({
    2024: YearCalendar("synthetic test calendar", special_sessions={SATURDAY: "Test session"})
})


class FakeProvider:
    name, price_adjustment = "yfinance", "split_adjusted"

    def __init__(self, make_bars, days):
        self.make_bars, self.days = make_bars, days

    def fetch_daily_bars(self, symbol, start, end):
        rows = [(d, 100.0, 90.0 if d == BAD_DAY else 110.0, 110.0 if d == BAD_DAY else 90.0,
                 101.0, 1000) for d in self.days]
        frame = self.make_bars(rows)
        return ProviderResponse(symbol, NOW, frame.set_index("timestamp"), frame, {})


def ingest(db, tmp_path, make_bars, *, days, now=NOW):
    return run_ingestion(
        db, provider=FakeProvider(make_bars, days), instruments=[AAA], calendar=NO_CALENDAR,
        snapshots=SnapshotStore(tmp_path / "data"), start=date(2024, 1, 1),
        end=date(2024, 1, 8), clock=lambda: now, retry_sleep=lambda _: None,
    )


def revalidate(db, calendar, *, dry_run=False):
    return revalidate_quarantine(db, calendar=calendar, dry_run=dry_run, clock=lambda: NOW)


def count(db, model, *where):
    with db() as session:
        return session.scalar(select(func.count()).select_from(model).where(*where))


DAYS = [date(2024, 1, d) for d in (1, 2, 3, 4, 5, 6, 8)]  # includes Saturday the 6th


def test_nothing_is_released_while_rules_are_unchanged(db, tmp_path, make_bars):
    ingest(db, tmp_path, make_bars, days=DAYS)
    summary = revalidate(db, NO_CALENDAR)
    report = summary.instruments[0]
    assert (report.checked, report.released, report.still_invalid) == (2, 0, 2)
    assert report.remaining_reasons == {"weekend_session": 1, "high_below_low": 1}


def test_row_valid_under_the_new_calendar_is_released_as_a_bar(db, tmp_path, make_bars):
    ingest(db, tmp_path, make_bars, days=DAYS)
    bars_before = count(db, MarketBar)

    report = revalidate(db, WITH_SPECIAL).instruments[0]
    assert report.released == 1 and report.still_invalid == 1

    assert count(db, MarketBar) == bars_before + 1
    with db() as session:
        bar = session.scalars(select(MarketBar).where(MarketBar.session_date == SATURDAY)).one()
        assert bar.revision == 1 and bar.is_current and float(bar.close) == 101.0
        assert bar.source_retrieved_at is not None  # provider's original retrieval time
        run = session.get(IngestionRun, bar.ingestion_run_id)
        assert run.pipeline == "market_data.revalidate" and run.status == "succeeded"
        saturday = session.scalars(select(QuarantinedBar).where(
            QuarantinedBar.session_date == SATURDAY)).one()
        assert saturday.status == "released" and saturday.resolved_by_run_id == run.id
        bad = session.scalars(select(QuarantinedBar).where(
            QuarantinedBar.session_date == BAD_DAY)).one()
        assert bad.status == "open" and bad.reasons == ["high_below_low"]


def test_released_bar_is_unchanged_by_the_next_ingest(db, tmp_path, make_bars):
    ingest(db, tmp_path, make_bars, days=DAYS)
    revalidate(db, WITH_SPECIAL)
    bars = count(db, MarketBar)
    # A later ingest with the same calendar sees the Saturday bar as valid and identical.
    report = run_ingestion(
        db, provider=FakeProvider(make_bars, DAYS), instruments=[AAA], calendar=WITH_SPECIAL,
        snapshots=SnapshotStore(tmp_path / "data"), start=date(2024, 1, 1),
        end=date(2024, 1, 8), clock=lambda: NOW, retry_sleep=lambda _: None,
    ).instruments[0]
    assert report.inserted == 0 and report.revised == 0 and count(db, MarketBar) == bars


def test_dry_run_changes_nothing(db, tmp_path, make_bars):
    ingest(db, tmp_path, make_bars, days=DAYS)
    bars, runs = count(db, MarketBar), count(db, IngestionRun)

    summary = revalidate(db, WITH_SPECIAL, dry_run=True)
    assert summary.run_id is None and summary.instruments[0].released == 1
    assert count(db, MarketBar) == bars and count(db, IngestionRun) == runs
    assert count(db, QuarantinedBar, QuarantinedBar.status == "open") == 2


def test_in_progress_rows_are_never_released(db, tmp_path, make_bars):
    monday_1530_ist = datetime(2024, 1, 8, 10, 0, tzinfo=UTC)
    ingest(db, tmp_path, make_bars, days=[date(2024, 1, 5), date(2024, 1, 8)],
           now=monday_1530_ist)
    # Later the same evening the row would pass, but its values are intraday, not final.
    report = revalidate(db, NO_CALENDAR).instruments[0]
    assert report.kept_in_progress == 1 and report.released == 0
    assert count(db, MarketBar, MarketBar.session_date == date(2024, 1, 8)) == 0
