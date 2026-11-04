import os
import socket
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

# Must be set before the application is imported anywhere in the test session.
os.environ["ENVIRONMENT"] = "test"

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
_real_connect = socket.socket.connect


def _guarded_connect(self, address):
    host = address[0] if isinstance(address, tuple) else address
    if host not in _LOCAL_HOSTS:
        raise RuntimeError(f"Tests must not use the network (tried to connect to {host!r})")
    return _real_connect(self, address)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """The test suite never calls live providers; any non-local connection fails the test."""
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)


IST = ZoneInfo("Asia/Kolkata")


def synthetic_bars(rows: list[tuple]) -> pd.DataFrame:
    """SYNTHETIC test data, not market data.

    Each row is (session_date, open, high, low, close, volume); session dates become 00:00
    Asia/Kolkata timestamps, the way the provider returns daily bars. Pass a pandas Timestamp
    instead of a date to control the timestamp exactly.
    """
    records = []
    for day, o, h, low, c, v in rows:
        ts = day if isinstance(day, pd.Timestamp) else pd.Timestamp(datetime.combine(day, time()),
                                                                     tz=IST)
        records.append({"timestamp": ts, "open": o, "high": h, "low": low, "close": c,
                        "volume": v})
    return pd.DataFrame(records, columns=["timestamp", "open", "high", "low", "close", "volume"])


@pytest.fixture
def make_bars():
    return synthetic_bars


@pytest.fixture
def weekday_rows():
    """SYNTHETIC: five valid bars for Mon 2024-01-01 .. Fri 2024-01-05."""
    return [
        (date(2024, 1, d), 100.0 + d, 105.0 + d, 95.0 + d, 101.0 + d, 1000 * d)
        for d in range(1, 6)
    ]
