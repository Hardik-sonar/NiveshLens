"""Phase 3 baseline report: data audit, exploratory statistics, label balance and walk-forward
baseline results on the development period (before the held-out test period).

Research estimates only. Nothing here measures profitability.
"""

import json
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import REPO_ROOT
from app.db.models import Instrument, MarketBar, QuarantinedBar
from ml.config import EvalConfig
from ml.data import DevelopmentData
from ml.evaluation.metrics import classification_metrics, regression_metrics
from ml.evaluation.splits import development_samples, walk_forward_folds
from ml.labels.directional import CLASSES, make_labels, on_grid
from ml.training.baselines import (
    DIRECTION_BASELINES,
    RETURN_BASELINES,
    predict_direction,
    predict_return,
)

TRADING_DAYS = 252  # convention for annualising daily volatility
REGIMES = ("low", "mid", "high")


@dataclass
class Report:
    meta: dict
    audit: dict
    eda: dict
    labels: dict
    results: dict

    def to_dict(self) -> dict:
        return {"meta": self.meta, "audit": self.audit, "eda": self.eda,
                "labels": self.labels, "results": self.results}


def build_report(data: DevelopmentData, config: EvalConfig,
                 session_factory: sessionmaker[Session] | None = None) -> Report:
    closes = {s: on_grid(g, data.grid) for s, g in data.bars.groupby("symbol")}
    labels = {(s, h): make_labels(closes[s], h, config.labels)
              for s in config.targets for h in config.horizons}
    meta = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": _git_commit(),
        "config_version": config.version,
        "config_sha256": config.sha256,
        "data_fingerprint_sha256": data.fingerprint,
        "latest_ingestion_run": data.latest_ingestion_run,
        "development_period_end_exclusive": data.before.isoformat(),
        "test_period_start": config.test_start.isoformat(),
        "test_period_loaded": False,
        "label_rule": (f"k={config.labels.k}, vol_window={config.labels.vol_window}, "
                       f"min_periods={config.labels.vol_min_periods}"),
    }
    return Report(
        meta=meta,
        audit=_audit(data, closes, config, session_factory),
        eda=_eda(closes, config),
        labels=_label_balance(labels, config),
        results=_baseline_results(labels, config),
    )


# --- audit ----------------------------------------------------------------------------------

def _audit(data, closes, config, session_factory) -> dict:
    db_counts = _db_counts(session_factory, list(config.targets)) if session_factory else {}
    out = {}
    for symbol in config.targets:
        series = closes[symbol]
        present = series.dropna()
        span = series.loc[present.index.min():present.index.max()]
        out[symbol] = {
            "first_session": str(present.index.min()),
            "last_session": str(present.index.max()),
            "bars": int(len(present)),
            "grid_sessions_in_span": int(len(span)),
            "missing_on_grid": int(span.isna().sum()),
            "missing_sample": [str(d) for d in span[span.isna()].index[:10]],
            **db_counts.get(symbol, {}),
        }
    return out


def _db_counts(session_factory, symbols) -> dict:
    out: dict[str, dict] = defaultdict(dict)
    with session_factory() as session:
        for symbol, n in session.execute(
            select(Instrument.symbol, func.count())
            .join(QuarantinedBar, QuarantinedBar.instrument_id == Instrument.id)
            .where(QuarantinedBar.status == "open", Instrument.symbol.in_(symbols))
            .group_by(Instrument.symbol)
        ):
            out[symbol]["open_quarantine_rows"] = int(n)
        for symbol, n in session.execute(
            select(Instrument.symbol, func.count())
            .join(MarketBar, MarketBar.instrument_id == Instrument.id)
            .where(MarketBar.is_current.is_(False), Instrument.symbol.in_(symbols))
            .group_by(Instrument.symbol)
        ):
            out[symbol]["non_current_bars"] = int(n)
    return out


# --- exploratory statistics -----------------------------------------------------------------

def _eda(closes, config) -> dict:
    daily = {s: np.log(closes[s]).diff().dropna() for s in config.targets}
    out: dict = {"summary": {}, "by_year": {}}
    for symbol, r in daily.items():
        out["summary"][symbol] = {
            "daily_returns": int(len(r)),
            "mean": float(r.mean()),
            "std": float(r.std()),
            "annualised_vol": float(r.std() * np.sqrt(TRADING_DAYS)),
            "skew": float(r.skew()),
            "excess_kurtosis": float(r.kurt()),
            "worst_day": [str(r.idxmin()), float(r.min())],
            "best_day": [str(r.idxmax()), float(r.max())],
        }
        series = closes[symbol].dropna()
        years = {}
        for year, chunk in series.groupby(lambda d: d.year):
            rets = r[[d.year == year for d in r.index]]
            running_max = chunk.cummax()
            years[int(year)] = {
                "log_return": float(np.log(chunk.iloc[-1] / chunk.iloc[0])),
                "annualised_vol": float(rets.std() * np.sqrt(TRADING_DAYS)),
                "max_drawdown": float((chunk / running_max - 1).min()),
            }
        out["by_year"][symbol] = years
    if len(config.targets) >= 2:
        a, b = config.targets[0], config.targets[1]
        joined = pd.concat([daily[a], daily[b]], axis=1, join="inner")
        out["correlation"] = {"pair": [a, b], "daily_return_corr": float(joined.corr().iloc[0, 1]),
                              "n": int(len(joined))}
    return out


# --- labels ---------------------------------------------------------------------------------

def _label_balance(labels, config) -> dict:
    out: dict = {}
    for (symbol, horizon), frame in labels.items():
        dev = development_samples(frame, config.test_start)
        shares = dev["label"].value_counts(normalize=True).reindex(CLASSES, fill_value=0)
        by_year = {
            int(y): g["label"].value_counts(normalize=True).reindex(CLASSES, fill_value=0)
            .round(3).to_dict()
            for y, g in dev.groupby(lambda d: d.year)
        }
        out.setdefault(symbol, {})[str(horizon)] = {
            "n": int(len(dev)), "shares": shares.round(3).to_dict(), "by_year": by_year,
        }
    return out


# --- baselines ------------------------------------------------------------------------------

def _baseline_results(labels, config) -> dict:
    out: dict = {}
    for (symbol, horizon), frame in labels.items():
        folds = walk_forward_folds(frame, first_eval_year=config.first_eval_year,
                                   test_start=config.test_start)
        direction = {name: _evaluate_direction(name, folds) for name in DIRECTION_BASELINES}
        returns = {}
        for name in RETURN_BASELINES:
            preds = [predict_return(name, f.train, f.eval) for f in folds]
            truth = [f.eval["forward_return"] for f in folds]
            returns[name] = regression_metrics(pd.concat(truth), pd.concat(preds))
        out.setdefault(symbol, {})[str(horizon)] = {
            "folds": [f.year for f in folds],
            "direction": direction,
            "return": returns,
        }
    return out


def _evaluate_direction(name, folds) -> dict:
    truth, hard, probs, regime, year = [], [], [], [], []
    per_year = {}
    for fold in folds:
        pred, proba = predict_direction(name, fold.train, fold.eval)
        cuts = fold.train["sigma"].quantile([1 / 3, 2 / 3]).to_numpy()  # training data only
        fold_regime = np.select([fold.eval["sigma"] <= cuts[0], fold.eval["sigma"] <= cuts[1]],
                                ["low", "mid"], default="high")
        truth.append(fold.eval["label"])
        hard.append(pred)
        probs.append(proba)
        regime.extend(fold_regime)
        year.extend([fold.year] * len(fold.eval))
        per_year[fold.year] = classification_metrics(fold.eval["label"], pred, None)[
            "balanced_accuracy"]

    y = pd.concat(truth).reset_index(drop=True)
    p = pd.concat(hard).reset_index(drop=True)
    has_probs = all(pr is not None for pr in probs)
    proba = np.vstack(probs) if has_probs else None
    pooled = classification_metrics(y, p, proba)

    by_regime = {}
    regime_arr = np.array(regime)
    for r in REGIMES:
        mask = regime_arr == r
        if mask.any():
            sub = classification_metrics(y[mask], p[mask], proba[mask] if has_probs else None)
            by_regime[r] = {k: sub[k] for k in ("n", "balanced_accuracy", "brier")}
    return {"pooled": pooled, "by_regime": by_regime, "balanced_accuracy_by_year": per_year}


# --- output ---------------------------------------------------------------------------------

def write_report(report: Report, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    json_path = out_dir / f"baseline_report_{stamp}.json"
    md_path = out_dir / f"baseline_report_{stamp}.md"
    json_path.write_text(json.dumps(report.to_dict(), indent=2, default=str), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return md_path, json_path


def render_markdown(report: Report) -> str:
    m = report.meta
    lines = [
        "# NiveshLens baseline report (Phase 3)",
        "",
        "> Research estimates on historical data. Not investment advice. These are naive "
        "baselines that later models must beat; nothing here measures profitability.",
        "",
        "## Provenance",
        "",
        *[f"- **{k}**: `{v}`" for k, v in m.items()],
        "",
        "Data source: yfinance (unofficial, prototype use only). The held-out test period "
        f"(from {m['test_period_start']}) was not loaded.",
        "",
        "## Data audit",
        "",
        "| symbol | first | last | bars | grid sessions | missing on grid | open quarantine "
        "| non-current bars |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    for s, a in report.audit.items():
        lines.append(f"| {s} | {a['first_session']} | {a['last_session']} | {a['bars']} | "
                     f"{a['grid_sessions_in_span']} | {a['missing_on_grid']} | "
                     f"{a.get('open_quarantine_rows', '-')} | {a.get('non_current_bars', '-')} |")
    lines += ["", "Missing sessions (first 10): " + "; ".join(
        f"{s}: {', '.join(a['missing_sample']) or 'none'}" for s, a in report.audit.items())]

    lines += ["", "## Exploratory statistics (daily log returns)", "",
              "| symbol | n | mean | std | ann. vol | skew | excess kurt. | worst day | best day |",
              "|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for s, e in report.eda["summary"].items():
        lines.append(
            f"| {s} | {e['daily_returns']} | {e['mean']:.5f} | {e['std']:.4f} | "
            f"{e['annualised_vol']:.3f} | {e['skew']:.2f} | {e['excess_kurtosis']:.1f} | "
            f"{e['worst_day'][0]} ({e['worst_day'][1]:.3f}) | "
            f"{e['best_day'][0]} ({e['best_day'][1]:.3f}) |")
    if "correlation" in report.eda:
        c = report.eda["correlation"]
        lines += ["", f"Daily return correlation {c['pair'][0]} vs {c['pair'][1]}: "
                  f"{c['daily_return_corr']:.3f} (n={c['n']})."]
    for s, years in report.eda["by_year"].items():
        lines += ["", f"### {s} by year", "",
                  "| year | log return | ann. vol | max drawdown |", "|---|---:|---:|---:|"]
        for y, v in years.items():
            lines.append(f"| {y} | {v['log_return']:.3f} | {v['annualised_vol']:.3f} | "
                         f"{v['max_drawdown']:.3f} |")

    lines += ["", "## Label balance (development period)", "",
              "| symbol | horizon | n | down | neutral | up |", "|---|---:|---:|---:|---:|---:|"]
    for s, hs in report.labels.items():
        for h, v in hs.items():
            sh = v["shares"]
            lines.append(f"| {s} | {h} | {v['n']} | {sh['down']:.3f} | {sh['neutral']:.3f} | "
                         f"{sh['up']:.3f} |")

    lines += ["", "## Baselines: walk-forward results (pooled over yearly folds)", "",
              "Chance level for balanced accuracy is 0.333. Brier: 0 best, 2 worst; "
              "log loss: lower is better.", "",
              "| symbol | horizon | baseline | n | accuracy | balanced acc. | macro P | macro R "
              "| Brier | log loss |",
              "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s, hs in report.results.items():
        for h, res in hs.items():
            for name, d in res["direction"].items():
                p = d["pooled"]
                lines.append(
                    f"| {s} | {h} | {name} | {p['n']} | {p['accuracy']:.3f} | "
                    f"{p['balanced_accuracy']:.3f} | {p['precision_macro']:.3f} | "
                    f"{p['recall_macro']:.3f} | {_fmt(p['brier'])} | {_fmt(p['log_loss'])} |")
    lines += ["", "### Return baselines", "",
              "| symbol | horizon | baseline | n | MAE | RMSE |", "|---|---:|---|---:|---:|---:|"]
    for s, hs in report.results.items():
        for h, res in hs.items():
            for name, r in res["return"].items():
                lines.append(f"| {s} | {h} | {name} | {r['n']} | {r['mae']:.5f} | "
                             f"{r['rmse']:.5f} |")
    lines += ["", "### By volatility regime (terciles of sigma, cut-offs from each fold's "
              "training data)", "",
              "| symbol | horizon | baseline | regime | n | balanced acc. | Brier |",
              "|---|---:|---|---|---:|---:|---:|"]
    for s, hs in report.results.items():
        for h, res in hs.items():
            for name, d in res["direction"].items():
                for regime, v in d["by_regime"].items():
                    lines.append(f"| {s} | {h} | {name} | {regime} | {v['n']} | "
                                 f"{v['balanced_accuracy']:.3f} | {_fmt(v['brier'])} |")
    lines += ["", "### Balanced accuracy by fold year (stability)", ""]
    for s, hs in report.results.items():
        for h, res in hs.items():
            years = res["folds"]
            lines += [f"**{s}, horizon {h}**", "",
                      "| baseline | " + " | ".join(map(str, years)) + " |",
                      "|---|" + "---:|" * len(years)]
            for name, d in res["direction"].items():
                vals = d["balanced_accuracy_by_year"]
                lines.append(f"| {name} | " + " | ".join(f"{vals[y]:.3f}" for y in years) + " |")
            lines.append("")
    lines += [
        "## Limitations",
        "",
        "- yfinance is unofficial; known index gaps are listed in the audit and are left as "
        "gaps (no label is formed across a missing endpoint).",
        "- Sessions before 2026 come from a consensus of 22 instruments, not an official "
        "calendar.",
        "- Overlapping labels (horizons 5 and 20) make pooled samples dependent, so the "
        "effective sample size is smaller than n.",
        "- Baselines only. No feature, model or trading-cost assumption is evaluated here.",
    ]
    return "\n".join(lines) + "\n"


def _fmt(value) -> str:
    return "n/a" if value is None else f"{value:.3f}"


def _git_commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO_ROOT,
                               capture_output=True, text=True, check=True).stdout.strip()
        return f"{sha}{' (uncommitted changes)' if dirty else ''}"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
