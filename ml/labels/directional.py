"""Volatility-scaled direction labels (labels-v1, see config/ml_evaluation.toml).

For a session t on the exchange session grid and horizon h:

    forward_return(t, h) = ln(C[t+h] / C[t])                (uses the future: this is the label)
    sigma(t)            = std of daily log returns over the trailing window ending at t
    threshold(t, h)      = k * sigma(t) * sqrt(h)          (known at the close of t)
    label                = up / down / neutral by comparing forward_return with +/- threshold

Prices are placed on the exchange session grid, so a missing bar is a gap, never silently
skipped: a label exists only when both C[t] and C[t+h] exist, and a daily return only when both
consecutive sessions exist. ``label_end`` is the session whose close completes the label; a
sample may only be used for training once ``label_end`` is in the past.
"""

from datetime import date

import numpy as np
import pandas as pd

from ml.config import LabelConfig

CLASSES = ("down", "neutral", "up")


def on_grid(bars: pd.DataFrame, grid: list[date]) -> pd.Series:
    """Close prices of one instrument indexed by the session grid (NaN where no bar)."""
    closes = bars.set_index("session_date")["close"].astype(float)
    return closes.reindex(pd.Index(grid, name="session_date"))


def make_labels(closes: pd.Series, horizon: int, config: LabelConfig) -> pd.DataFrame:
    """One row per grid session with a complete label; see module docstring."""
    if horizon < 1:
        raise ValueError("horizon must be >= 1")
    log_close = np.log(closes)
    daily = log_close.diff()
    sigma = daily.rolling(config.vol_window, min_periods=config.vol_min_periods).std()
    threshold = config.k * sigma * np.sqrt(horizon)

    forward = log_close.shift(-horizon) - log_close
    past = log_close - log_close.shift(horizon)  # trailing return, known at t
    grid = pd.Series(closes.index, index=closes.index)
    frame = pd.DataFrame({
        "forward_return": forward,
        "past_return": past,
        "sigma": sigma,
        "threshold": threshold,
        "label_end": grid.shift(-horizon),
    })
    frame["label"] = classify(frame["forward_return"], frame["threshold"])
    frame["past_label"] = classify(frame["past_return"], frame["threshold"])
    frame = frame[frame["label"].notna()].copy()
    frame.index.name = "session_date"
    frame["horizon"] = horizon
    return frame


def classify(returns: pd.Series, threshold: pd.Series) -> pd.Series:
    """up / down / neutral, or NA when the return or threshold is missing."""
    out = pd.Series(pd.NA, index=returns.index, dtype="object")
    known = returns.notna() & threshold.notna()
    out[known & (returns > threshold)] = "up"
    out[known & (returns < -threshold)] = "down"
    out[known & (returns.abs() <= threshold)] = "neutral"
    return out
