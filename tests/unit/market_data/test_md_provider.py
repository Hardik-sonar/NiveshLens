"""Provider adapter tests. The yfinance Ticker is replaced by fakes; no network is used."""

import hashlib
import json
from datetime import UTC, date, datetime

import pandas as pd
import pytest
from yfinance import exceptions as yfe

from pipelines.market_data.providers.base import ProviderError, fetch_with_retries
from pipelines.market_data.providers.yfinance_provider import YFinanceProvider
from pipelines.market_data.snapshots import SnapshotStore, safe_name

RETRIEVED = datetime(2024, 1, 6, 12, 0, tzinfo=UTC)


def yahoo_frame() -> pd.DataFrame:
    """SYNTHETIC frame shaped like yfinance ``history(auto_adjust=False, actions=True)``."""
    index = pd.DatetimeIndex(
        pd.to_datetime(["2024-01-01", "2024-01-02"]).tz_localize("Asia/Kolkata"), name="Date"
    )
    return pd.DataFrame(
        {
            "Open": [100.0, 101.0], "High": [102.0, 103.0], "Low": [99.0, 100.0],
            "Close": [101.0, 102.0], "Adj Close": [99.5, 100.5], "Volume": [1000, 2000],
            "Dividends": [0.0, 0.0], "Stock Splits": [0.0, 0.0],
        },
        index=index,
    )


class FakeTicker:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def history(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.result


def provider_for(ticker):
    return YFinanceProvider(ticker_factory=lambda symbol: ticker, clock=lambda: RETRIEVED)


def test_returns_raw_and_canonical_bars():
    ticker = FakeTicker(result=yahoo_frame())
    response = provider_for(ticker).fetch_daily_bars("TEST.NS", date(2024, 1, 1), date(2024, 1, 2))
    assert list(response.bars.columns) == ["timestamp", "open", "high", "low", "close", "volume"]
    assert response.bars["close"].tolist() == [101.0, 102.0]
    assert "Adj Close" in response.raw.columns  # raw kept unchanged for the snapshot
    assert response.retrieved_at == RETRIEVED


def test_requests_unadjusted_unrepaired_data_with_exclusive_end():
    ticker = FakeTicker(result=yahoo_frame())
    provider_for(ticker).fetch_daily_bars("TEST.NS", date(2024, 1, 1), date(2024, 1, 2))
    call = ticker.calls[0]
    assert call["auto_adjust"] is False and call["repair"] is False and call["keepna"] is True
    assert call["start"] == "2024-01-01" and call["end"] == "2024-01-03"
    assert call["interval"] == "1d" and call["raise_errors"] is True


def test_empty_response_is_a_non_retryable_error():
    with pytest.raises(ProviderError) as info:
        provider_for(FakeTicker(result=pd.DataFrame())).fetch_daily_bars(
            "TEST.NS", date(2024, 1, 1), date(2024, 1, 2))
    assert not info.value.retryable


def test_missing_columns_is_an_error():
    frame = yahoo_frame().drop(columns=["Volume"])
    with pytest.raises(ProviderError, match="missing columns"):
        provider_for(FakeTicker(result=frame)).fetch_daily_bars(
            "TEST.NS", date(2024, 1, 1), date(2024, 1, 2))


@pytest.mark.parametrize(
    ("error", "retryable"),
    [
        (yfe.YFRateLimitError(), True),
        (yfe.YFPricesMissingError("TEST.NS", "no data"), False),
        (yfe.YFTzMissingError("TEST.NS"), False),
        (ConnectionError("reset"), True),
        (TimeoutError(), True),
    ],
)
def test_provider_exceptions_are_classified(error, retryable):
    with pytest.raises(ProviderError) as info:
        provider_for(FakeTicker(error=error)).fetch_daily_bars(
            "TEST.NS", date(2024, 1, 1), date(2024, 1, 2))
    assert info.value.retryable is retryable


def test_error_messages_do_not_leak_exception_text():
    error = ConnectionError("https://user:secret@example.test failed")
    with pytest.raises(ProviderError) as info:
        provider_for(FakeTicker(error=error)).fetch_daily_bars(
            "TEST.NS", date(2024, 1, 1), date(2024, 1, 2))
    assert "secret" not in str(info.value)


class FlakyProvider:
    name, price_adjustment = "fake", "none"

    def __init__(self, failures, retryable=True):
        self.failures, self.retryable, self.calls = failures, retryable, 0

    def fetch_daily_bars(self, symbol, start, end):
        self.calls += 1
        if self.calls <= self.failures:
            raise ProviderError("temporary", retryable=self.retryable)
        return "ok"


def test_retries_with_exponential_backoff_then_succeeds():
    delays = []
    provider = FlakyProvider(failures=2)
    result = fetch_with_retries(provider, "X", date(2024, 1, 1), date(2024, 1, 2),
                                attempts=3, backoff_seconds=1.5, sleep=delays.append)
    assert result == "ok" and provider.calls == 3 and delays == [1.5, 3.0]


def test_gives_up_after_the_last_attempt():
    provider = FlakyProvider(failures=5)
    with pytest.raises(ProviderError):
        fetch_with_retries(provider, "X", date(2024, 1, 1), date(2024, 1, 2),
                           attempts=3, sleep=lambda _: None)
    assert provider.calls == 3


def test_does_not_retry_non_retryable_errors():
    provider = FlakyProvider(failures=1, retryable=False)
    with pytest.raises(ProviderError):
        fetch_with_retries(provider, "X", date(2024, 1, 1), date(2024, 1, 2),
                           sleep=lambda _: None)
    assert provider.calls == 1


def test_snapshot_saves_raw_parquet_and_manifest(tmp_path):
    response = provider_for(FakeTicker(result=yahoo_frame())).fetch_daily_bars(
        "M&M.NS", date(2024, 1, 1), date(2024, 1, 2))
    record = SnapshotStore(tmp_path).save("yfinance", "1d", response, run_id=7)

    assert record.path.parent.name == "M_M.NS" and record.rows == 2
    assert hashlib.sha256(record.path.read_bytes()).hexdigest() == record.sha256
    pd.testing.assert_frame_equal(pd.read_parquet(record.path), response.raw)

    manifest = tmp_path / "raw" / "market_data" / "manifest.jsonl"
    entry = json.loads(manifest.read_text(encoding="utf-8").strip())
    assert entry["sha256"] == record.sha256 and entry["run_id"] == 7
    assert entry["provider_symbol"] == "M&M.NS" and entry["request"]["auto_adjust"] == "False"


def test_safe_name():
    assert safe_name("^NSEI") == "_NSEI"
    assert safe_name("M&M.NS") == "M_M.NS"
