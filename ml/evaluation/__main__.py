"""Command line: ``python -m ml.evaluation baseline-report``.

Builds the Phase 3 baseline report from stored bars of the development period (before the
held-out test period) and writes Markdown and JSON to ``<data_dir>/reports/``.
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_engine
from ml.config import DEFAULT_PATH, load_eval_config
from ml.data import load_development_data
from ml.evaluation.report import build_report, write_report
from pipelines.market_data.calendar import DEFAULT_CALENDAR_PATH, load_calendar


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.evaluation", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--calendar", type=Path, default=DEFAULT_CALENDAR_PATH)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("baseline-report", help="write the Phase 3 baseline report")
    args = parser.parse_args(argv)

    configure_logging("WARNING")
    config = load_eval_config(args.config)
    session_factory = sessionmaker(bind=get_engine())
    data = load_development_data(
        session_factory, symbols=list(config.targets), calendar=load_calendar(args.calendar),
        before=config.test_start, test_start=config.test_start,
    )
    report = build_report(data, config, session_factory)
    md_path, json_path = write_report(report, get_settings().data_dir / "reports")
    print(f"Baseline report written:\n  {md_path}\n  {json_path}")
    print("Research estimates only; the held-out test period was not loaded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
