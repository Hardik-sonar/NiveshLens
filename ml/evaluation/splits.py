"""Chronological walk-forward folds with purging.

Fold for year Y (expanding window):
- train: samples whose label is complete before Y-01-01 (label_end < Y-01-01)
- eval:  samples dated in year Y
Every sample (train or eval) must have label_end < test_start, so no price from the held-out
test period is used, not even as the end of a label.
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd


@dataclass(frozen=True)
class Fold:
    year: int
    train: pd.DataFrame
    eval: pd.DataFrame


def development_samples(labels: pd.DataFrame, test_start: date) -> pd.DataFrame:
    dates = pd.Series(labels.index, index=labels.index)
    keep = (dates < test_start) & (labels["label_end"] < test_start)
    return labels[keep]


def walk_forward_folds(labels: pd.DataFrame, *, first_eval_year: int,
                       test_start: date) -> list[Fold]:
    samples = development_samples(labels, test_start)
    dates = pd.Series(samples.index, index=samples.index)
    folds = []
    for year in range(first_eval_year, test_start.year):
        start, end = date(year, 1, 1), min(date(year + 1, 1, 1), test_start)
        train = samples[samples["label_end"] < start]
        evaluation = samples[(dates >= start) & (dates < end)]
        if len(train) and len(evaluation):
            folds.append(Fold(year, train, evaluation))
    return folds
