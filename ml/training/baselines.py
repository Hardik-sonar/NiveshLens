"""Naive and simple statistical baselines. Each is fitted on a fold's training rows only.

Direction (3-class):
- climatology: predicts the training class frequencies; hard label = most frequent class
- persistence: hard label = the trailing h-session move classified with today's threshold
  (``past_label``); probabilities = P(label | past_label) estimated on training rows
- always_up:   hard label "up"; no probabilities

Return (regression):
- zero:  forecast 0
- drift: forecast the mean forward return of the training rows
"""

import numpy as np
import pandas as pd

from ml.labels.directional import CLASSES

DIRECTION_BASELINES = ("climatology", "persistence", "always_up")
RETURN_BASELINES = ("zero", "drift")
# Laplace smoothing so no class gets probability 0 (log loss would be infinite).
ALPHA = 1.0


def _frequencies(labels: pd.Series) -> np.ndarray:
    counts = labels.value_counts().reindex(CLASSES, fill_value=0).to_numpy(dtype=float)
    return (counts + ALPHA) / (counts.sum() + ALPHA * len(CLASSES))


def predict_direction(name: str, train: pd.DataFrame,
                      evaluation: pd.DataFrame) -> tuple[pd.Series, np.ndarray | None]:
    n = len(evaluation)
    if name == "climatology":
        probs = _frequencies(train["label"])
        hard = pd.Series([CLASSES[int(np.argmax(probs))]] * n, index=evaluation.index)
        return hard, np.tile(probs, (n, 1))
    if name == "persistence":
        table = {}
        overall = _frequencies(train["label"])
        for past in CLASSES:
            rows = train[train["past_label"] == past]
            table[past] = _frequencies(rows["label"]) if len(rows) else overall
        hard = evaluation["past_label"].where(evaluation["past_label"].notna(),
                                              CLASSES[int(np.argmax(overall))])
        probs = np.vstack([table.get(p, overall) for p in hard])
        return hard, probs
    if name == "always_up":
        return pd.Series(["up"] * n, index=evaluation.index), None
    raise ValueError(f"Unknown direction baseline: {name}")


def predict_return(name: str, train: pd.DataFrame, evaluation: pd.DataFrame) -> pd.Series:
    if name == "zero":
        return pd.Series(0.0, index=evaluation.index)
    if name == "drift":
        return pd.Series(float(train["forward_return"].mean()), index=evaluation.index)
    raise ValueError(f"Unknown return baseline: {name}")
