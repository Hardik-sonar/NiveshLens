"""Validation rules, tested on small SYNTHETIC frames (not market data)."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pandas as pd
import pytest

from pipelines.market_data.calendar import TradingCalendar, YearCalendar
from pipelines.market_data.validation import (
    REASONS,
    check_freshness,
    consensus_sessions,
    find_missing_sessions,
    validate_bars,
)

# SYNTHETIC calendar: 2024-01-03 is a made-up holiday, 2024-01-06 (Sat) a made-up special session.
CAL = TradingCalendar({
    2024: YearCalendar(
        source="synthetic test calendar",
        holidays={date(2024, 1, 3): "Test holiday"},
        special_sessions={date(2024, 1, 6): "Test special session"},
    )
})
EMPTY_CAL = TradingCalendar()
# Well after the synthetic sessions, so none are "future" or "in progress".
LATER = datetime(2024, 6, 1, 12, 0, tzinfo=UTC)


def run(frame, calendar=EMPTY_CAL, now=LATER):
    return validate_bars(frame, calendar=calendar, now=now)


def reasons_by_date(result):
    return {r.session_date: set(r.reasons) for r in result.rejected}


def test_valid_bars_are_all_accepted(make_bars, weekday_rows):
    result = run(make_bars(weekday_rows))
    assert len(result.accepted) == 5 and result.rejected == []
    first = result.accepted[0]
    assert first.session_date == date(2024, 1, 1)
    assert first.open == Decimal("101.0000") and first.volume == 1000


def test_prices_are_rounded_to_four_places(make_bars):
    result = run(make_bars([(date(2024, 1, 2), 100.123456, 101.0, 99.0, 100.00004, 1)]))
    bar = result.accepted[0]
    assert bar.open == Decimal("100.1235") and bar.close == Decimal("100.0000")


def test_every_reason_code_is_documented():
    assert all(isinstance(text, str) and text for text in REASONS.values())


# --- duplicates ---------------------------------------------------------------------------------

def test_duplicate_sessions_are_all_rejected(make_bars):
    rows = [(date(2024, 1, 2), 100, 101, 99, 100, 1), (date(2024, 1, 2), 100, 102, 99, 101, 2),
            (date(2024, 1, 4), 100, 101, 99, 100, 1)]
    result = run(make_bars(rows))
    assert [b.session_date for b in result.accepted] == [date(2024, 1, 4)]
    assert len(result.rejected) == 2
    assert all("duplicate_session" in r.reasons for r in result.rejected)


# --- malformed OHLC -----------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("o", "h", "low", "c", "expected"),
    [
        (100, 99, 101, 100, "high_below_low"),
        (102, 101, 99, 100, "open_outside_range"),
        (98, 101, 99, 100, "open_outside_range"),
        (100, 101, 99, 102, "close_outside_range"),
        (100, 101, 99, 98, "close_outside_range"),
        (0, 101, 99, 100, "non_positive_price"),
        (100, 101, -1, 100, "non_positive_price"),
        (None, 101, 99, 100, "missing_price"),
        (100, float("nan"), 99, 100, "missing_price"),
        (100, float("inf"), 99, 100, "missing_price"),
        ("abc", 101, 99, 100, "missing_price"),
    ],
)
def test_malformed_ohlc_is_rejected(make_bars, o, h, low, c, expected):
    result = run(make_bars([(date(2024, 1, 2), o, h, low, c, 10)]))
    assert result.accepted == []
    assert expected in result.rejected[0].reasons


def test_inverted_range_skips_range_checks(make_bars):
    result = run(make_bars([(date(2024, 1, 2), 200, 99, 101, 50, 10)]))
    assert result.rejected[0].reasons == ("high_below_low",)


def test_prices_on_the_range_boundary_are_valid(make_bars):
    result = run(make_bars([(date(2024, 1, 2), 99, 101, 99, 101, 10)]))
    assert len(result.accepted) == 1


def test_a_row_reports_every_failing_rule(make_bars):
    result = run(make_bars([(date(2024, 1, 6), 0, 101, 99, 102, -5)]))  # Saturday
    assert set(result.rejected[0].reasons) == {
        "non_positive_price", "open_outside_range", "close_outside_range", "negative_volume",
        "weekend_session",
    }


# --- placeholder rows ---------------------------------------------------------------------------

@pytest.mark.parametrize("volume", [0, None])
def test_flat_bar_without_volume_is_a_placeholder(make_bars, volume):
    result = run(make_bars([(date(2024, 1, 2), 100, 100, 100, 100, volume)]))
    assert result.rejected[0].reasons == ("no_trades_placeholder",)


def test_flat_bar_with_volume_is_accepted(make_bars):
    result = run(make_bars([(date(2024, 1, 2), 100, 100, 100, 100, 5)]))
    assert len(result.accepted) == 1


def test_moving_bar_with_zero_volume_is_accepted(make_bars):
    # Index bars often have zero volume at the provider.
    result = run(make_bars([(date(2024, 1, 2), 100, 101, 99, 100, 0)]))
    assert len(result.accepted) == 1


# --- volume -------------------------------------------------------------------------------------

def test_negative_volume_is_rejected(make_bars):
    result = run(make_bars([(date(2024, 1, 2), 100, 101, 99, 100, -1)]))
    assert result.rejected[0].reasons == ("negative_volume",)


def test_fractional_volume_is_rejected(make_bars):
    result = run(make_bars([(date(2024, 1, 2), 100, 101, 99, 100, 10.5)]))
    assert result.rejected[0].reasons == ("non_integer_volume",)


@pytest.mark.parametrize("volume", [None, float("nan"), 0])
def test_missing_or_zero_volume_is_accepted(make_bars, volume):
    # Index volumes are often absent or zero at the provider.
    result = run(make_bars([(date(2024, 1, 2), 100, 101, 99, 100, volume)]))
    assert len(result.accepted) == 1
    assert result.accepted[0].volume == (0 if volume == 0 else None)


# --- timestamps and time zones ------------------------------------------------------------------

def test_timezone_naive_timestamp_is_rejected(make_bars):
    result = run(make_bars([(pd.Timestamp("2024-01-02"), 100, 101, 99, 100, 1)]))
    assert result.rejected[0].reasons == ("timestamp_missing_timezone",)
    assert result.rejected[0].session_date is None


def test_utc_timestamp_maps_to_the_indian_session_date(make_bars):
    # 2024-01-01 18:30 UTC is 2024-01-02 00:00 in Asia/Kolkata.
    ts = pd.Timestamp("2024-01-01 18:30", tz="UTC")
    result = run(make_bars([(ts, 100, 101, 99, 100, 1)]))
    assert result.accepted[0].session_date == date(2024, 1, 2)


def test_non_midnight_local_timestamp_is_rejected(make_bars):
    ts = pd.Timestamp("2024-01-02 09:15", tz="Asia/Kolkata")
    result = run(make_bars([(ts, 100, 101, 99, 100, 1)]))
    assert result.rejected[0].reasons == ("timestamp_not_session_start",)


def test_unparseable_timestamp_is_rejected(make_bars):
    frame = make_bars([(date(2024, 1, 2), 100, 101, 99, 100, 1)])
    frame["timestamp"] = ["not a date"]
    result = run(frame)
    assert result.rejected[0].reasons == ("bad_timestamp",)


def test_rejected_rows_keep_raw_values(make_bars):
    result = run(make_bars([(date(2024, 1, 2), 100, 99, 101, 100, 7)]))
    rejected = result.rejected[0]
    assert rejected.raw_values == {"open": 100, "high": 99, "low": 101, "close": 100, "volume": 7}
    assert rejected.raw_timestamp.startswith("2024-01-02 00:00:00+05:30")


# --- calendar -----------------------------------------------------------------------------------

def test_weekend_bar_is_rejected(make_bars):
    result = run(make_bars([(date(2024, 1, 7), 100, 101, 99, 100, 1)]))  # Sunday
    assert result.rejected[0].reasons == ("weekend_session",)


def test_official_holiday_bar_is_rejected(make_bars):
    result = run(make_bars([(date(2024, 1, 3), 100, 101, 99, 100, 1)]), calendar=CAL)
    assert result.rejected[0].reasons == ("holiday_session",)


def test_listed_special_session_on_a_weekend_is_accepted(make_bars):
    result = run(make_bars([(date(2024, 1, 6), 100, 101, 99, 100, 1)]), calendar=CAL)
    assert len(result.accepted) == 1


def test_weekday_in_uncovered_year_is_accepted(make_bars):
    result = run(make_bars([(date(2024, 1, 3), 100, 101, 99, 100, 1)]), calendar=EMPTY_CAL)
    assert len(result.accepted) == 1


# --- future and in-progress sessions ------------------------------------------------------------

def test_future_session_is_rejected(make_bars):
    now = datetime(2024, 1, 2, 12, 0, tzinfo=UTC)
    result = run(make_bars([(date(2024, 1, 3), 100, 101, 99, 100, 1)]), now=now)
    assert result.rejected[0].reasons == ("future_session",)


def test_todays_bar_before_cutoff_is_not_final(make_bars):
    now = datetime(2024, 1, 2, 10, 0, tzinfo=UTC)  # 15:30 IST
    result = run(make_bars([(date(2024, 1, 2), 100, 101, 99, 100, 1)]), now=now)
    assert result.rejected[0].reasons == ("session_in_progress",)


def test_todays_bar_after_cutoff_is_accepted(make_bars):
    now = datetime(2024, 1, 2, 13, 0, tzinfo=UTC)  # 18:30 IST
    result = run(make_bars([(date(2024, 1, 2), 100, 101, 99, 100, 1)]), now=now)
    assert len(result.accepted) == 1


# --- missing sessions ---------------------------------------------------------------------------

def test_consensus_needs_the_share_of_active_instruments():
    d = [date(2024, 1, n) for n in range(1, 6)]
    presence = {
        "A": set(d), "B": set(d) - {d[1]}, "C": set(d) - {d[1], d[2]},
    }
    consensus = consensus_sessions(presence, min_share=2 / 3, min_instruments=3)
    assert d[1] not in consensus.sessions  # 1 of 3
    assert d[2] in consensus.sessions  # 2 of 3
    assert consensus.bar_counts[d[1]] == 1 and consensus.active_count(d[1]) == 3


def test_consensus_only_counts_instruments_already_trading():
    d = [date(2024, 1, n) for n in range(1, 6)]
    # D lists on the 4th: before that it is not active, so 3 of 3 traded on the 2nd.
    presence = {"A": set(d), "B": set(d), "C": set(d), "D": {d[3], d[4]}}
    consensus = consensus_sessions(presence)
    assert consensus.active_count(d[1]) == 3 and consensus.active_count(d[3]) == 4
    assert d[1] in consensus.sessions


def test_consensus_is_not_checkable_with_too_few_instruments():
    d = [date(2024, 1, n) for n in range(1, 4)]
    consensus = consensus_sessions({"A": set(d), "B": set(d)}, min_instruments=3)
    assert consensus.sessions == frozenset() and not consensus.is_checkable(d[0])


def test_find_missing_sessions():
    expected = [date(2024, 1, d) for d in (1, 2, 4, 5)]
    present = [date(2024, 1, 1), date(2024, 1, 5), date(2024, 1, 9)]
    assert find_missing_sessions(present, expected) == [date(2024, 1, 2), date(2024, 1, 4)]


def test_calendar_sessions_exclude_weekends_and_holidays():
    sessions = CAL.sessions(date(2024, 1, 1), date(2024, 1, 7))
    assert sessions == [date(2024, 1, d) for d in (1, 2, 4, 5, 6)]


# --- staleness ----------------------------------------------------------------------------------

def test_fresh_when_latest_is_the_expected_session():
    now = datetime(2024, 1, 5, 13, 0, tzinfo=UTC)  # Fri 18:30 IST
    fresh = check_freshness(date(2024, 1, 5), calendar=CAL, now=now)
    assert not fresh.is_stale and fresh.sessions_behind == 0 and fresh.calendar_known


def test_before_cutoff_previous_session_is_expected():
    now = datetime(2024, 1, 5, 6, 0, tzinfo=UTC)  # Fri 11:30 IST
    fresh = check_freshness(date(2024, 1, 4), calendar=CAL, now=now)
    assert fresh.expected_latest_session == date(2024, 1, 4) and not fresh.is_stale


def test_weekend_expects_fridays_session():
    now = datetime(2024, 1, 7, 6, 0, tzinfo=UTC)  # Sunday
    fresh = check_freshness(date(2024, 1, 5), calendar=EMPTY_CAL, now=now)
    assert fresh.expected_latest_session == date(2024, 1, 5) and not fresh.is_stale


def test_stale_counts_sessions_behind_skipping_holidays():
    now = datetime(2024, 1, 5, 13, 0, tzinfo=UTC)
    fresh = check_freshness(date(2024, 1, 1), calendar=CAL, now=now)
    # Expected 2, 4, 5 (3 is the synthetic holiday).
    assert fresh.is_stale and fresh.sessions_behind == 3


def test_staleness_flags_uncovered_calendar():
    now = datetime(2024, 1, 5, 13, 0, tzinfo=UTC)
    fresh = check_freshness(date(2024, 1, 4), calendar=EMPTY_CAL, now=now)
    assert fresh.is_stale and not fresh.calendar_known


def test_no_data_is_stale():
    fresh = check_freshness(None, calendar=CAL, now=LATER)
    assert fresh.is_stale and fresh.latest_session is None
