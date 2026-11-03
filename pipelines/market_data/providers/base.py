"""Provider adapter interface. Provider-specific code stays behind this boundary."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

import pandas as pd

logger = logging.getLogger(__name__)

# Canonical columns every provider must return (one row per bar, as received, not cleaned).
CANONICAL_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


class ProviderError(Exception):
    """A provider request failed. The message is safe to show and log (no secrets)."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class ProviderResponse:
    provider_symbol: str
    retrieved_at: datetime  # UTC, when the response was received
    raw: pd.DataFrame  # exactly as returned by the provider, saved to the raw snapshot
    bars: pd.DataFrame  # CANONICAL_COLUMNS; values untouched, only renamed/selected
    request: dict[str, str]


class MarketDataProvider(Protocol):
    name: str
    # How the provider's OHLC prices are adjusted, stored on every bar.
    price_adjustment: str

    def fetch_daily_bars(self, provider_symbol: str, start: date, end: date) -> ProviderResponse:
        """Daily bars for sessions in [start, end] (both inclusive)."""
        ...


def fetch_with_retries(
    provider: MarketDataProvider,
    provider_symbol: str,
    start: date,
    end: date,
    *,
    attempts: int = 3,
    backoff_seconds: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> ProviderResponse:
    """Call the provider, retrying retryable errors with exponential backoff."""
    for attempt in range(1, attempts + 1):
        try:
            return provider.fetch_daily_bars(provider_symbol, start, end)
        except ProviderError as exc:
            if not exc.retryable or attempt == attempts:
                raise
            delay = backoff_seconds * 2 ** (attempt - 1)
            logger.warning(
                "Provider request failed, retrying",
                extra={"symbol": provider_symbol, "attempt": attempt, "delay_s": delay,
                       "error": str(exc)},
            )
            sleep(delay)
    raise AssertionError("unreachable")
