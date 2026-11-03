"""yfinance adapter (unofficial Yahoo Finance wrapper). Prototype and learning use only.

See docs/data_sources.md for limitations and the (unreviewed) terms status.

Settings chosen so the provider does not alter data before we see it:
- ``auto_adjust=False``: OHLC are Yahoo's split-adjusted, not dividend-adjusted, prices.
- ``repair=False``: yfinance does not "repair" suspected bad prices.
- ``keepna=True``: rows with missing values are returned, so validation can quarantine them.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pandas as pd

from pipelines.market_data.providers.base import CANONICAL_COLUMNS, ProviderError, ProviderResponse

_COLUMN_MAP = {"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"}


def _default_ticker_factory(symbol: str) -> Any:
    import yfinance as yf

    return yf.Ticker(symbol)


def _classify(exc: Exception) -> ProviderError:
    """Map yfinance/network exceptions to ProviderError without leaking internals."""
    try:
        from yfinance import exceptions as yfe
    except ImportError:  # pragma: no cover - yfinance is a declared dependency
        yfe = None
    name = type(exc).__name__
    if yfe is not None and isinstance(exc, yfe.YFRateLimitError):
        return ProviderError("Rate limited by provider", retryable=True)
    if yfe is not None and isinstance(exc, yfe.YFTickerMissingError):
        # Covers YFPricesMissingError and YFTzMissingError: symbol unknown/delisted or no data.
        return ProviderError(f"Symbol has no data at provider ({name})", retryable=False)
    # Network errors, timeouts and unexpected provider responses: worth retrying.
    return ProviderError(f"Provider request failed ({name})", retryable=True)


class YFinanceProvider:
    name = "yfinance"
    price_adjustment = "split_adjusted"

    def __init__(
        self,
        ticker_factory: Callable[[str], Any] = _default_ticker_factory,
        timeout_seconds: int = 30,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._ticker_factory = ticker_factory
        self._timeout = timeout_seconds
        self._clock = clock

    def fetch_daily_bars(self, provider_symbol: str, start: date, end: date) -> ProviderResponse:
        # Yahoo's `end` is exclusive.
        request = {
            "symbol": provider_symbol,
            "interval": "1d",
            "start": start.isoformat(),
            "end_exclusive": (end + timedelta(days=1)).isoformat(),
            "auto_adjust": "False",
            "repair": "False",
            "keepna": "True",
            "actions": "True",
        }
        try:
            raw = self._ticker_factory(provider_symbol).history(
                start=start.isoformat(),
                end=(end + timedelta(days=1)).isoformat(),
                interval="1d",
                auto_adjust=False,
                actions=True,
                repair=False,
                keepna=True,
                timeout=self._timeout,
                raise_errors=True,
            )
        except Exception as exc:  # noqa: BLE001 - classified into a safe ProviderError
            raise _classify(exc) from exc
        retrieved_at = self._clock()

        if not isinstance(raw, pd.DataFrame):
            raise ProviderError("Provider returned an unexpected response type", retryable=True)
        if raw.empty:
            raise ProviderError(
                "Provider returned no rows for the requested range", retryable=False
            )
        missing = [c for c in _COLUMN_MAP if c not in raw.columns]
        if missing:
            raise ProviderError(f"Provider response is missing columns {missing}", retryable=False)

        bars = raw[list(_COLUMN_MAP)].rename(columns=_COLUMN_MAP)
        bars = bars.rename_axis("timestamp").reset_index()
        return ProviderResponse(
            provider_symbol=provider_symbol,
            retrieved_at=retrieved_at,
            raw=raw,
            bars=bars[CANONICAL_COLUMNS],
            request=request,
        )
