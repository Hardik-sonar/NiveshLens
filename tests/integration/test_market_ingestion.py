"""End-to-end ingestion against a migrated SQLite database with a fake provider (no network).

All bars here are SYNTHETIC test data.
"""

from datetime import UTC, date, datetime

from sqlalchemy import func, select

from app.db.models import IngestionRun, Instrument, MarketBar, QuarantinedBar
from pipelines.market_data.calendar import TradingCalendar, YearCalendar
from pipelines.market_data.ingest import run_ingestion
from pipelines.market_data.providers.base import ProviderError, ProviderResponse
from pipelines.market_data.snapshots import SnapshotStore
from pipelines.market_data.universe import UniverseInstrument

NOW = datetime(2024, 1, 8, 13, 0, tzinfo=UTC)  # Monday 18:30 IST
START, END = date(2024, 1, 1), date(2024, 1, 8)
SESSIONS = [date(2024, 1, d) for d in (1, 2, 3, 4, 5, 8)]  # synthetic weekdays

NIFTY = UniverseInstrument("NIFTY50", "NSE", "index", "NIFTY 50", "^NSEI")
AAA = UniverseInstrument("AAA", "NSE", "equity", "AAA (synthetic)", "AAA.NS", sector="Test")
BBB = UniverseInstrument("BBB", "NSE", "equity", "BBB (synthetic)", "BBB.NS", sector="Test2")
CCC = UniverseInstrument("CCC", "NSE", "equity", "CCC (synthetic)", "CCC.NS", sector="Test3")
ALL = (NIFTY, AAA, BBB, CCC)


def rows(days, *, close_overrides=None, bad=()):
    close_overrides = close_overrides or {}
    out = []
    for day in days:
        high, low = (90.0, 110.0) if day in bad else (110.0, 90.0)  # bad: high < low
        out.append((day, 100.0, high, low, close_overrides.get(day, 101.0), 1000))
    return out


class FakeProvider:
    name = "fake"
    price_adjustment = "split_adjusted"

    def __init__(self, make_bars, data):
        self.make_bars, self.data = make_bars, data

    def fetch_daily_bars(self, symbol, start, end):
        spec = self.data[symbol]
        if isinstance(spec, ProviderError):
            raise spec
        frame = self.make_bars(spec)
        raw = frame.set_index("timestamp")
        return ProviderResponse(symbol, NOW, raw, frame, {"symbol": symbol})


def ingest(db, tmp_path, provider, *, dry_run=False, now=NOW, instruments=ALL,
           calendar=None):
    return run_ingestion(
        None if dry_run else db,
        provider=provider,
        instruments=list(instruments),
        calendar=calendar or TradingCalendar(),
        snapshots=None if dry_run else SnapshotStore(tmp_path / "data"),
        start=START,
        end=END,
        dry_run=dry_run,
        clock=lambda: now,
        retry_sleep=lambda _: None,
    )


def count(db, model, *where):
    with db() as session:
        return session.scalar(select(func.count()).select_from(model).where(*where))


def baseline_data():
    aaa_days = [d for d in SESSIONS if d != date(2024, 1, 4)]  # AAA misses Thursday
    return {
        "^NSEI": rows(SESSIONS),
        "AAA.NS": rows(aaa_days, bad={date(2024, 1, 3)}),
        "BBB.NS": ProviderError("Symbol has no data at provider", retryable=False),
        "CCC.NS": rows(SESSIONS),
    }


def by_symbol(summary):
    return {r.symbol: r for r in summary.instruments}


def test_first_run_stores_valid_bars_and_quarantines_bad_rows(db, tmp_path, make_bars):
    summary = ingest(db, tmp_path, FakeProvider(make_bars, baseline_data()))
    reports = by_symbol(summary)

    assert summary.status == "partial"  # BBB failed, the others were stored
    assert reports["BBB"].status == "failed" and "no data" in reports["BBB"].error
    assert reports["NIFTY50"].inserted == 6
    aaa = reports["AAA"]
    assert (aaa.fetched, aaa.accepted, aaa.rejected, aaa.inserted) == (5, 4, 1, 4)
    assert aaa.reject_reasons == {"high_below_low": 1}
    # Missing vs the consensus (NIFTY50 and CCC traded): Thursday (absent), Wednesday (bad).
    assert aaa.missing_sessions == 2
    assert aaa.missing_sample == ["2024-01-03", "2024-01-04"]
    assert "consensus" in aaa.missing_check_basis
    assert reports["NIFTY50"].missing_sessions == 0
    assert aaa.latest_session == "2024-01-08" and aaa.stale is False

    assert count(db, MarketBar) == 16
    assert count(db, Instrument) == 3  # BBB never fetched, so never created
    with db() as session:
        bad = session.scalars(select(QuarantinedBar)).one()
        assert bad.reasons == ["high_below_low"] and bad.session_date == date(2024, 1, 3)
        assert bad.raw_values["high"] == 90.0
        run = session.scalars(select(IngestionRun)).one()
        assert run.status == "partial" and "BBB" in run.error
        assert run.summary["totals"]["inserted"] == 16
    assert len(list((tmp_path / "data").rglob("*.parquet"))) == 3


def test_consensus_detects_gaps_in_the_index_itself(db, tmp_path, make_bars):
    data = baseline_data()
    data["^NSEI"] = rows([d for d in SESSIONS if d != date(2024, 1, 2)])  # index gap
    reports = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, data)))
    # AAA and CCC both traded on the 2nd, so 2 of 3 instruments: a session NIFTY50 is missing.
    assert reports["NIFTY50"].missing_sessions == 1
    assert reports["NIFTY50"].missing_sample == ["2024-01-02"]


def test_consensus_uses_stored_bars_of_instruments_not_fetched(db, tmp_path, make_bars):
    ingest(db, tmp_path, FakeProvider(make_bars, baseline_data()))
    report = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, baseline_data()),
                              instruments=(AAA,)))["AAA"]
    assert report.missing_sessions == 2  # still judged against NIFTY50 and CCC from the DB


def test_too_few_instruments_means_not_checked(db, tmp_path, make_bars):
    report = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, baseline_data()),
                              instruments=(NIFTY, AAA)))["AAA"]
    assert report.missing_sessions == 0 and "not checked" in report.missing_check_basis


def test_calendar_conflicts_are_reported(db, tmp_path, make_bars):
    # SYNTHETIC calendar: Friday the 5th listed as a holiday, but every instrument has a bar;
    # Thursday the 4th is a session in the calendar, but no instrument traded it.
    calendar = TradingCalendar({2024: YearCalendar("synthetic", holidays={date(2024, 1, 5): "x"})})
    days = [d for d in SESSIONS if d != date(2024, 1, 4)]
    data = {"^NSEI": rows(days), "AAA.NS": rows(days), "CCC.NS": rows(days),
            "BBB.NS": rows(days)}
    summary = ingest(db, tmp_path, FakeProvider(make_bars, data), calendar=calendar)

    assert summary.calendar_conflicts == [{
        "date": "2024-01-04", "calendar": "session", "instruments_with_bars": 0,
        "instruments_active": 4,
    }]
    # Bars on the listed holiday are quarantined (and reported there), not counted as traded.
    assert by_symbol(summary)["AAA"].reject_reasons == {"holiday_session": 1}


def test_rerun_with_identical_data_changes_nothing(db, tmp_path, make_bars):
    provider = FakeProvider(make_bars, baseline_data())
    ingest(db, tmp_path, provider)
    second = by_symbol(ingest(db, tmp_path, provider))

    assert second["NIFTY50"].inserted == 0 and second["NIFTY50"].unchanged == 6
    assert second["AAA"].inserted == 0 and second["AAA"].unchanged == 4
    assert count(db, MarketBar) == 16
    assert count(db, MarketBar, MarketBar.revision > 1) == 0
    assert count(db, IngestionRun) == 2

    # The same bad row is quarantined once, not once per run.
    assert (second["AAA"].quarantine_new, second["AAA"].quarantine_seen) == (0, 1)
    with db() as session:
        bad = session.scalars(select(QuarantinedBar)).one()
        assert bad.seen_count == 2 and bad.status == "open"
        assert bad.first_seen_run_id == 1 and bad.last_seen_run_id == 2


def test_revised_bar_becomes_a_new_revision(db, tmp_path, make_bars):
    data = baseline_data()
    ingest(db, tmp_path, FakeProvider(make_bars, data))
    data["AAA.NS"] = rows([d for d in SESSIONS if d != date(2024, 1, 4)],
                          close_overrides={date(2024, 1, 2): 105.0}, bad={date(2024, 1, 3)})
    report = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, data)))["AAA"]

    assert report.revised == 1 and report.unchanged == 3 and report.inserted == 0
    assert count(db, MarketBar) == 17
    with db() as session:
        history = session.scalars(
            select(MarketBar).where(MarketBar.session_date == date(2024, 1, 2),
                                    MarketBar.instrument_id == _id(session, "AAA"))
            .order_by(MarketBar.revision)
        ).all()
    assert [(b.revision, b.is_current, float(b.close)) for b in history] == [
        (1, False, 101.0), (2, True, 105.0)]


def test_bars_missing_from_a_refetch_are_reported_not_deleted(db, tmp_path, make_bars):
    data = baseline_data()
    ingest(db, tmp_path, FakeProvider(make_bars, data))
    data["^NSEI"] = rows(SESSIONS[1:])  # provider no longer returns 2024-01-01
    report = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, data)))["NIFTY50"]

    assert report.missing_from_provider == 1
    assert count(db, MarketBar, MarketBar.session_date == date(2024, 1, 1),
                 MarketBar.is_current.is_(True)) == 3  # NIFTY50, AAA and CCC, all kept


def test_in_progress_bar_is_superseded_by_the_final_bar(db, tmp_path, make_bars):
    monday_1530_ist = datetime(2024, 1, 8, 10, 0, tzinfo=UTC)
    data = baseline_data()
    data["AAA.NS"] = rows(SESSIONS, close_overrides={date(2024, 1, 8): 104.0})  # intraday value
    early = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, data), now=monday_1530_ist))
    assert early["AAA"].reject_reasons == {"session_in_progress": 1}

    data["AAA.NS"] = rows(SESSIONS)  # final value after the close
    late = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, data)))["AAA"]
    assert late.inserted == 1 and late.quarantine_superseded == 1
    with db() as session:
        row = session.scalars(select(QuarantinedBar).where(
            QuarantinedBar.provider_symbol == "AAA.NS",
            QuarantinedBar.session_date == date(2024, 1, 8))).one()
        assert row.status == "superseded" and row.resolved_by_run_id == 2


def test_row_still_sent_invalid_is_not_superseded_by_an_older_bar(db, tmp_path, make_bars):
    data = baseline_data()
    ingest(db, tmp_path, FakeProvider(make_bars, data))
    # The provider now sends a broken row for a session we already stored: keep it visible.
    data["^NSEI"] = rows(SESSIONS, bad={date(2024, 1, 2)})
    report = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, data)))["NIFTY50"]
    assert report.quarantine_new == 1 and report.quarantine_superseded == 0
    assert count(db, QuarantinedBar, QuarantinedBar.status == "open",
                 QuarantinedBar.provider_symbol == "^NSEI") == 1


def test_stored_bar_that_now_fails_a_rule_is_retracted(db, tmp_path, make_bars):
    from pipelines.market_data.store import content_hash
    from pipelines.market_data.validation import CleanBar, to_price

    ingest(db, tmp_path, FakeProvider(make_bars, baseline_data()))
    day = date(2024, 1, 5)
    # Simulate a placeholder bar stored before the rule existed (SYNTHETIC values).
    price = to_price(101.0)
    with db() as session, session.begin():
        bar = session.scalars(select(MarketBar).where(
            MarketBar.instrument_id == _id(session, "AAA"), MarketBar.session_date == day)).one()
        bar.open = bar.high = bar.low = bar.close = price
        bar.volume = 0
        bar.content_hash = content_hash(CleanBar(day, price, price, price, price, 0, ""),
                                        "split_adjusted")

    data = baseline_data()
    data["AAA.NS"] = [r if r[0] != day else (day, 101.0, 101.0, 101.0, 101.0, 0)
                      for r in data["AAA.NS"]]
    report = by_symbol(ingest(db, tmp_path, FakeProvider(make_bars, data)))["AAA"]

    assert report.retracted == 1 and report.reject_reasons["no_trades_placeholder"] == 1
    with db() as session:
        bars = session.scalars(select(MarketBar).where(
            MarketBar.instrument_id == _id(session, "AAA"), MarketBar.session_date == day)).all()
    assert [(b.revision, b.is_current) for b in bars] == [(1, False)]  # kept, not current
    assert report.missing_sessions == 3  # the 5th now counts as missing (others traded it)


def test_dry_run_writes_nothing(db, tmp_path, make_bars):
    summary = ingest(db, tmp_path, FakeProvider(make_bars, baseline_data()), dry_run=True)
    assert summary.run_id is None and by_symbol(summary)["AAA"].accepted == 4
    assert by_symbol(summary)["AAA"].missing_sessions == 2  # consensus from in-memory bars
    assert count(db, MarketBar) == 0 and count(db, IngestionRun) == 0
    assert not (tmp_path / "data").exists()


def _id(session, symbol):
    return session.scalar(select(Instrument.id).where(Instrument.symbol == symbol))
