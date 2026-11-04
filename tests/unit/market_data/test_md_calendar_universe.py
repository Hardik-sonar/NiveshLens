from datetime import date

import pytest

from pipelines.market_data.calendar import CalendarError, load_calendar
from pipelines.market_data.universe import UniverseError, load_universe

# SYNTHETIC calendar file content for tests (not real NSE holidays).
SYNTHETIC_CALENDAR = """
[years.2030]
source = "synthetic test data"
holidays = [{ date = 2030-01-02, name = "Test holiday" }]
special_sessions = [{ date = 2030-01-05, name = "Test special session" }]
"""


def test_calendar_loads_holidays_and_special_sessions(tmp_path):
    path = tmp_path / "cal.toml"
    path.write_text(SYNTHETIC_CALENDAR, encoding="utf-8")
    cal = load_calendar(path)
    assert cal.is_covered(2030) and not cal.is_covered(2031)
    assert cal.is_session(date(2030, 1, 2)) is False  # holiday
    assert cal.non_session_reason(date(2030, 1, 2)) == "exchange_holiday"
    assert cal.is_session(date(2030, 1, 5)) is True  # Saturday special session
    assert cal.is_session(date(2030, 1, 3)) is True
    assert cal.is_session(date(2031, 1, 3)) is None  # weekday, uncovered year
    assert cal.is_session(date(2031, 1, 4)) is False  # Saturday is always closed
    assert cal.non_session_reason(date(2031, 1, 4)) == "weekend"


def test_calendar_rejects_year_without_source(tmp_path):
    path = tmp_path / "cal.toml"
    path.write_text('[years.2030]\nholidays = []\n', encoding="utf-8")
    with pytest.raises(CalendarError, match="no source"):
        load_calendar(path)


def test_calendar_rejects_date_in_wrong_year(tmp_path):
    path = tmp_path / "cal.toml"
    path.write_text('[years.2030]\nsource = "x"\nholidays = [{ date = 2029-12-31 }]\n',
                    encoding="utf-8")
    with pytest.raises(CalendarError, match="bad date"):
        load_calendar(path)


def test_repository_calendar_file_loads():
    load_calendar()


def test_repository_universe_matches_the_selection_rule():
    universe = load_universe()
    equities = [i for i in universe.instruments if i.instrument_type == "equity"]
    indices = [i for i in universe.instruments if i.instrument_type == "index"]
    assert len(equities) == 20
    assert {i.yahoo_symbol for i in indices} == {"^NSEI", "^BSESN"}
    assert universe.history_start == date(2010, 1, 1)
    weights = [i.weight_pct for i in equities]
    assert weights == sorted(weights, reverse=True), "equities are listed by index weight"
    assert all(i.yahoo_symbol == f"{i.symbol}.NS" for i in equities)


def test_select_puts_indices_first_and_filters():
    universe = load_universe()
    chosen = universe.select(["reliance", "NIFTY50"])
    assert [i.symbol for i in chosen] == ["NIFTY50", "RELIANCE"]


def test_select_rejects_unknown_symbols():
    with pytest.raises(UniverseError, match="NOTREAL"):
        load_universe().select(["NOTREAL"])


def _write_universe(tmp_path, instruments: str, max_per_sector: int = 1):
    path = tmp_path / "u.toml"
    path.write_text(
        f"[selection]\nmax_per_sector = {max_per_sector}\n[defaults]\nhistory_start = 2010-01-01\n"
        + instruments,
        encoding="utf-8",
    )
    return path


EQUITY = """
[[instruments]]
symbol = "{sym}"
exchange = "NSE"
type = "equity"
name = "{sym} (synthetic)"
sector = "Banks"
yahoo = "{sym}.NS"
"""


def test_universe_enforces_sector_cap(tmp_path):
    path = _write_universe(tmp_path, EQUITY.format(sym="AAA") + EQUITY.format(sym="BBB"))
    with pytest.raises(UniverseError, match="Sector cap"):
        load_universe(path)


def test_universe_rejects_duplicates(tmp_path):
    path = _write_universe(tmp_path, EQUITY.format(sym="AAA") * 2, max_per_sector=5)
    with pytest.raises(UniverseError, match="Duplicate"):
        load_universe(path)


def test_universe_requires_fields(tmp_path):
    path = _write_universe(tmp_path, '[[instruments]]\nsymbol = "AAA"\n')
    with pytest.raises(UniverseError, match="missing"):
        load_universe(path)
