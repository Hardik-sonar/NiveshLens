"""Splits, baselines and metrics on SYNTHETIC label frames (not market data)."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from ml.evaluation.metrics import brier_multiclass, classification_metrics, regression_metrics
from ml.evaluation.splits import development_samples, walk_forward_folds
from ml.labels.directional import CLASSES
from ml.training.baselines import predict_direction, predict_return

TEST_START = date(2024, 1, 1)


def label_frame(start=date(2014, 1, 1), end=date(2024, 6, 30), horizon=20):
    days = pd.bdate_range(start, end).date
    rng = np.random.default_rng(3)
    frame = pd.DataFrame({
        "label": rng.choice(CLASSES, len(days)),
        "past_label": rng.choice(CLASSES, len(days)),
        "forward_return": rng.normal(0.001, 0.01, len(days)),
        "sigma": rng.uniform(0.005, 0.02, len(days)),
        "label_end": [d + timedelta(days=horizon * 7 // 5) for d in days],
    }, index=pd.Index(days, name="session_date"))
    return frame


def test_development_samples_never_reach_into_the_test_period():
    dev = development_samples(label_frame(), TEST_START)
    assert max(dev.index) < TEST_START and dev["label_end"].max() < TEST_START


def test_walk_forward_folds_are_chronological_and_purged():
    folds = walk_forward_folds(label_frame(), first_eval_year=2016, test_start=TEST_START)
    assert [f.year for f in folds] == list(range(2016, 2024))
    for fold in folds:
        year_start = date(fold.year, 1, 1)
        assert fold.train["label_end"].max() < year_start  # purged: labels complete before
        assert min(fold.eval.index) >= year_start
        assert max(fold.eval.index) < date(fold.year + 1, 1, 1)
        assert not set(fold.train.index) & set(fold.eval.index)
        assert fold.eval["label_end"].max() < TEST_START
    assert len(folds[1].train) > len(folds[0].train)  # expanding window


def test_climatology_uses_smoothed_training_frequencies():
    train = pd.DataFrame({"label": ["up", "up", "up", "down"]})
    ev = pd.DataFrame(index=range(2))
    hard, proba = predict_direction("climatology", train, ev)
    assert list(hard) == ["up", "up"]
    # (counts + 1) / (4 + 3): down 2/7, neutral 1/7, up 4/7
    np.testing.assert_allclose(proba[0], [2 / 7, 1 / 7, 4 / 7])


def test_persistence_uses_past_label_and_training_transitions():
    train = pd.DataFrame({"label": ["up", "up", "down", "neutral"],
                          "past_label": ["up", "up", "down", "down"]})
    ev = pd.DataFrame({"past_label": ["up", "down", pd.NA]})
    hard, proba = predict_direction("persistence", train, ev)
    assert list(hard[:2]) == ["up", "down"]
    assert hard.iloc[2] == "up"  # no past label: fall back to the training majority
    np.testing.assert_allclose(proba[0], [1 / 5, 1 / 5, 3 / 5])  # after past "up": 2 ups


def test_return_baselines():
    train = pd.DataFrame({"forward_return": [0.01, 0.03]})
    ev = pd.DataFrame(index=range(3))
    assert list(predict_return("zero", train, ev)) == [0.0] * 3
    assert list(predict_return("drift", train, ev)) == pytest.approx([0.02] * 3)


def test_unknown_baseline_is_an_error():
    with pytest.raises(ValueError):
        predict_direction("magic", pd.DataFrame({"label": []}), pd.DataFrame())


def test_brier_and_classification_metrics():
    y = ["up", "down"]
    proba = np.array([[0.0, 0.0, 1.0], [0.5, 0.5, 0.0]])
    assert brier_multiclass(y, proba) == pytest.approx((0 + 0.5) / 2)
    m = classification_metrics(pd.Series(y), pd.Series(["up", "neutral"]), proba)
    assert m["accuracy"] == 0.5 and m["n"] == 2 and m["log_loss"] > 0
    assert classification_metrics(pd.Series(y), pd.Series(y), None)["brier"] is None


def test_regression_metrics():
    m = regression_metrics(pd.Series([0.0, 0.0]), pd.Series([0.1, -0.3]))
    assert m["mae"] == pytest.approx(0.2) and m["rmse"] == pytest.approx(np.sqrt(0.05))
