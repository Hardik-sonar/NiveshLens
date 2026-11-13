"""Evaluation metrics for direction (3-class) and return forecasts."""

import math

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    log_loss,
    precision_score,
    recall_score,
)

from ml.labels.directional import CLASSES

EPS = 1e-15


def classification_metrics(y_true: pd.Series, y_pred: pd.Series,
                           proba: np.ndarray | None) -> dict[str, float | int | None]:
    """``proba`` columns follow CLASSES (down, neutral, up); None for hard-label baselines."""
    y_true, y_pred = list(y_true), list(y_pred)
    out: dict[str, float | int | None] = {
        "n": len(y_true),
        "accuracy": accuracy_score(y_true, y_pred),
        "balanced_accuracy": balanced_accuracy_score(y_true, y_pred),
        "precision_macro": precision_score(y_true, y_pred, labels=list(CLASSES),
                                           average="macro", zero_division=0),
        "recall_macro": recall_score(y_true, y_pred, labels=list(CLASSES), average="macro",
                                     zero_division=0),
        "brier": None,
        "log_loss": None,
    }
    if proba is not None:
        out["brier"] = brier_multiclass(y_true, proba)
        out["log_loss"] = log_loss(y_true, np.clip(proba, EPS, 1.0), labels=list(CLASSES))
    return out


def brier_multiclass(y_true: list[str], proba: np.ndarray) -> float:
    """Mean over samples of sum_k (p_k - 1[y = k])^2; 0 is perfect, 2 is worst."""
    onehot = np.array([[1.0 if y == c else 0.0 for c in CLASSES] for y in y_true])
    return float(np.mean(np.sum((proba - onehot) ** 2, axis=1)))


def regression_metrics(y_true: pd.Series, y_pred: pd.Series) -> dict[str, float | int]:
    err = np.asarray(y_pred, dtype=float) - np.asarray(y_true, dtype=float)
    return {"n": len(err), "mae": float(np.mean(np.abs(err))),
            "rmse": math.sqrt(float(np.mean(err ** 2)))}
