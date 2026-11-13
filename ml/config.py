"""Phase 3 evaluation settings from ``config/ml_evaluation.toml`` (fixed before any results)."""

import hashlib
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.core.config import REPO_ROOT

DEFAULT_PATH = REPO_ROOT / "config" / "ml_evaluation.toml"


@dataclass(frozen=True)
class LabelConfig:
    k: float
    vol_window: int
    vol_min_periods: int


@dataclass(frozen=True)
class EvalConfig:
    version: str
    targets: tuple[str, ...]
    horizons: tuple[int, ...]
    labels: LabelConfig
    test_start: date
    first_eval_year: int
    sha256: str  # of the config file, recorded in every report


def load_eval_config(path: Path = DEFAULT_PATH) -> EvalConfig:
    raw_bytes = Path(path).read_bytes()
    raw = tomllib.loads(raw_bytes.decode("utf-8"))
    labels, splits = raw["labels"], raw["splits"]
    config = EvalConfig(
        version=raw["version"],
        targets=tuple(raw["targets"]),
        horizons=tuple(int(h) for h in raw["horizons"]),
        labels=LabelConfig(float(labels["k"]), int(labels["vol_window"]),
                           int(labels["vol_min_periods"])),
        test_start=splits["test_start"],
        first_eval_year=int(splits["first_eval_year"]),
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
    )
    if config.first_eval_year >= config.test_start.year:
        raise ValueError("first_eval_year must be before the test period")
    if any(h < 1 for h in config.horizons) or config.labels.k <= 0:
        raise ValueError("horizons must be >= 1 and k > 0")
    return config
