from datetime import date

from pipelines.market_data.calendar import load_calendar


def test_repository_calendar_2026_matches_the_nse_circular():
    cal = load_calendar()
    assert cal.is_covered(2026)
    holidays = cal.years[2026].holidays
    # NSE/CMTR/71775: 15 weekday + 3 weekend holidays; NSE/CMTR/72260: 2026-01-15.
    assert len(holidays) == 19
    assert cal.is_session(date(2026, 1, 15)) is False
    assert cal.is_session(date(2026, 3, 3)) is False  # Holi
    assert cal.is_session(date(2026, 10, 20)) is False  # Dussehra
    assert cal.is_session(date(2026, 10, 29)) is True  # ordinary Thursday
    assert cal.is_session(date(2026, 11, 8)) is True  # Muhurat special session (Sunday)
    assert cal.is_session(date(2026, 11, 7)) is False  # ordinary Saturday
