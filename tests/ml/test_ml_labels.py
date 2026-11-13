"""Direction labels on SYNTHETIC price series (not market data)."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from ml.config import LabelConfig
from ml.labels.directional import classify, make_labels

CFG = LabelConfig(k=0.5, vol_window=5, vol_min_periods=5)


def series(log_returns, start=date(2020, 1, 1)):
    """SYNTHETIC closes on a grid of consecutive days, starting at 100."""
    closes = 100 * np.exp(np.concatenate([[0.0], np.cumsum(log_returns)]))
    grid = [start + timedelta(days=i) for i in range(len(closes))]
    return pd.Series(closes, index=pd.Index(grid, name="session_date"))


RNG = np.random.default_rng(7)
CLOSES = series(RNG.normal(0, 0.01, 60))


def test_forward_return_threshold_and_label_match_the_definition():
    labels = make_labels(CLOSES, 3, CFG)
    t = labels.index[10]
    i = list(CLOSES.index).index(t)
    expected_fwd = np.log(CLOSES.iloc[i + 3] / CLOSES.iloc[i])
    daily = np.log(CLOSES).diff()
    expected_sigma = daily.iloc[i - 4:i + 1].std()
    row = labels.loc[t]
    assert row["forward_return"] == pytest.approx(expected_fwd)
    assert row["sigma"] == pytest.approx(expected_sigma)
    assert row["threshold"] == pytest.approx(0.5 * expected_sigma * np.sqrt(3))
    expected = ("up" if expected_fwd > row["threshold"]
                else "down" if expected_fwd < -row["threshold"] else "neutral")
    assert row["label"] == expected
    assert row["label_end"] == CLOSES.index[i + 3]


def test_no_label_without_enough_history_or_future():
    labels = make_labels(CLOSES, 5, CFG)
    assert labels.index.min() == CLOSES.index[5]  # 5 daily returns needed for sigma
    assert labels.index.max() == CLOSES.index[-6]  # needs C[t+5]


def test_inputs_known_at_t_do_not_depend_on_later_prices():
    """Leakage check: changing a later price must not change anything known at t."""
    base = make_labels(CLOSES, 1, CFG)
    changed = CLOSES.copy()
    changed.iloc[40] *= 1.5
    after = make_labels(changed, 1, CFG)
    known_at_t = ["sigma", "threshold", "past_return", "past_label"]
    earlier = [d for d in base.index if d < CLOSES.index[40]]
    pd.testing.assert_frame_equal(base.loc[earlier, known_at_t], after.loc[earlier, known_at_t])
    # Only the label whose window ends at the changed price may change before it.
    differs = base.loc[earlier, "forward_return"] != after.loc[earlier, "forward_return"]
    assert list(base.loc[earlier][differs].index) == [CLOSES.index[39]]


def test_missing_bar_is_a_gap_not_skipped():
    gappy = CLOSES.copy()
    gappy.iloc[30] = np.nan
    labels = make_labels(gappy, 2, CFG)
    assert CLOSES.index[28] not in labels.index  # its endpoint t+2 is missing
    assert CLOSES.index[30] not in labels.index  # its start is missing
    # The gap removes the daily returns into and out of it (positions 30 and 31), so sigma
    # (5 of 5 required) only exists again once the window is past them: position 36.
    assert not set(CLOSES.index[31:36]) & set(labels.index)
    assert labels.loc[CLOSES.index[36], "sigma"] == pytest.approx(
        np.log(gappy).diff().iloc[32:37].std())


def test_classify_boundaries():
    r = pd.Series([0.02, -0.02, 0.01, -0.01, 0.005, np.nan])
    th = pd.Series([0.01] * 5 + [0.01])
    assert list(classify(r, th)) == ["up", "down", "neutral", "neutral", "neutral", pd.NA]


def test_horizon_must_be_positive():
    with pytest.raises(ValueError):
        make_labels(CLOSES, 0, CFG)
