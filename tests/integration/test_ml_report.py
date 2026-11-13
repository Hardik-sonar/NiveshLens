"""Development-data loading and the baseline report on a SYNTHETIC database (no market data)."""

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from ml.config import EvalConfig, LabelConfig
from ml.data import HeldOutPeriodError, load_development_data
from ml.evaluation.report import build_report, render_markdown, write_report
from pipelines.market_data.calendar import TradingCalendar
from pipelines.market_data.ingest import run_ingestion
from pipelines.market_data.providers.base import ProviderResponse
from pipelines.market_data.snapshots import SnapshotStore
from pipelines.market_data.universe import UniverseInstrument

NOW = datetime(2024, 4, 1, 13, 0, tzinfo=UTC)
TEST_START = date(2024, 1, 1)
INSTRUMENTS = [
    UniverseInstrument("IDX1", "NSE", "index", "Synthetic index 1", "IDX1"),
    UniverseInstrument("IDX2", "BSE", "index", "Synthetic index 2", "IDX2"),
    UniverseInstrument("EQ1", "NSE", "equity", "Synthetic equity", "EQ1.NS", sector="Test"),
]
CONFIG = EvalConfig(version="test", targets=("IDX1", "IDX2"), horizons=(1, 5),
                    labels=LabelConfig(0.5, 20, 15), test_start=TEST_START,
                    first_eval_year=2022, sha256="test")


class RandomWalkProvider:
    """SYNTHETIC random-walk bars for weekdays 2020-01-01 .. 2024-03-29."""

    name, price_adjustment = "yfinance", "split_adjusted"

    def fetch_daily_bars(self, symbol, start, end):
        days = pd.bdate_range("2020-01-01", "2024-03-29")
        rng = np.random.default_rng(abs(hash(symbol)) % 2**32)
        close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, len(days))))
        frame = pd.DataFrame({
            "timestamp": days.tz_localize("Asia/Kolkata"),
            "open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
            "volume": 1000,
        })
        return ProviderResponse(symbol, NOW, frame.set_index("timestamp"), frame, {})


@pytest.fixture
def loaded_db(db, tmp_path):
    run_ingestion(db, provider=RandomWalkProvider(), instruments=INSTRUMENTS,
                  calendar=TradingCalendar(), snapshots=SnapshotStore(tmp_path / "data"),
                  start=date(2020, 1, 1), end=date(2024, 3, 31), clock=lambda: NOW,
                  retry_sleep=lambda _: None)
    return db


def test_loading_the_test_period_is_refused(loaded_db):
    with pytest.raises(HeldOutPeriodError):
        load_development_data(loaded_db, symbols=["IDX1"], calendar=TradingCalendar(),
                              before=date(2024, 6, 1), test_start=TEST_START)


def test_development_data_stops_before_the_test_period(loaded_db):
    data = load_development_data(loaded_db, symbols=["IDX1", "IDX2"],
                                 calendar=TradingCalendar(), before=TEST_START,
                                 test_start=TEST_START)
    assert data.bars["session_date"].max() < TEST_START
    assert max(data.grid) < TEST_START
    assert set(data.bars["symbol"]) == {"IDX1", "IDX2"}
    assert len(data.fingerprint) == 64


def test_baseline_report_end_to_end(loaded_db, tmp_path):
    data = load_development_data(loaded_db, symbols=list(CONFIG.targets),
                                 calendar=TradingCalendar(), before=TEST_START,
                                 test_start=TEST_START)
    report = build_report(data, CONFIG, loaded_db)

    assert report.meta["test_period_loaded"] is False
    res = report.results["IDX1"]["1"]
    assert res["folds"] == [2022, 2023]
    assert set(res["direction"]) == {"climatology", "persistence", "always_up"}
    assert 0 <= res["direction"]["climatology"]["pooled"]["balanced_accuracy"] <= 1
    assert res["direction"]["always_up"]["pooled"]["brier"] is None
    assert report.audit["IDX1"]["missing_on_grid"] == 0
    assert "correlation" in report.eda

    markdown = render_markdown(report)
    assert "Not investment advice" in markdown and "## Baselines" in markdown
    md, js = write_report(report, tmp_path / "reports")
    assert md.exists() and js.exists()
