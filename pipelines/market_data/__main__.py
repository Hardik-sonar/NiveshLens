"""Command line: ``python -m pipelines.market_data <command>``.

Commands:
  list-universe     Show the configured instruments.
  verify-universe   Check every provider symbol still returns recent data (no writes).
  ingest            Fetch, validate and store daily bars, then print a summary.
  revalidate-quarantine
                    Re-check open quarantined rows against the current calendar and rules;
                    store the ones that now pass (no provider calls).
"""

import argparse
import json
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import configure_logging
from pipelines.market_data.calendar import DEFAULT_CALENDAR_PATH, load_calendar
from pipelines.market_data.providers.base import ProviderError, fetch_with_retries
from pipelines.market_data.providers.yfinance_provider import YFinanceProvider
from pipelines.market_data.universe import DEFAULT_UNIVERSE_PATH, UniverseError, load_universe

DISCLAIMER = "Prototype data from an unofficial source (yfinance). Research use only."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipelines.market_data", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE_PATH)
    parser.add_argument("--calendar", type=Path, default=DEFAULT_CALENDAR_PATH)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("list-universe", help="show configured instruments")

    verify = commands.add_parser("verify-universe", help="check provider symbols resolve")
    verify.add_argument("--symbols", nargs="+")

    ingest = commands.add_parser("ingest", help="fetch, validate and store daily bars")
    ingest.add_argument("--symbols", nargs="+", help="universe symbols, e.g. NIFTY50 RELIANCE")
    ingest.add_argument("--start", type=date.fromisoformat,
                        help="first session date (default: universe history_start)")
    ingest.add_argument("--end", type=date.fromisoformat, help="last session date (default: today)")
    ingest.add_argument("--dry-run", action="store_true",
                        help="fetch and validate only; write nothing")
    ingest.add_argument("--json", action="store_true", help="print the summary as JSON")

    revalidate = commands.add_parser("revalidate-quarantine",
                                     help="re-check open quarantined rows (no provider calls)")
    revalidate.add_argument("--symbols", nargs="+")
    revalidate.add_argument("--dry-run", action="store_true",
                            help="report what would change; write nothing")

    args = parser.parse_args(argv)
    configure_logging("WARNING")
    try:
        universe = load_universe(args.universe)
        if args.command == "list-universe":
            return _list_universe(universe)
        selected = universe.select(getattr(args, "symbols", None))
        if args.command == "verify-universe":
            return _verify(selected)
        if args.command == "revalidate-quarantine":
            return _revalidate(args, selected)
        return _ingest(args, universe, selected)
    except UniverseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _list_universe(universe) -> int:
    print(f"history_start={universe.history_start}  interval={universe.interval}  "
          f"max_per_sector={universe.max_per_sector}")
    print(f"{'symbol':<11} {'exch':<4} {'type':<6} {'provider':<14} {'weight%':>7}  sector")
    for i in universe.instruments:
        weight = f"{i.weight_pct:.2f}" if i.weight_pct is not None else ""
        print(f"{i.symbol:<11} {i.exchange:<4} {i.instrument_type:<6} {i.yahoo_symbol:<14} "
              f"{weight:>7}  {i.sector or ''}")
    return 0


def _verify(selected) -> int:
    provider = YFinanceProvider()
    end = date.today()
    start = end - timedelta(days=10)
    failures = 0
    print(DISCLAIMER)
    for inst in selected:
        try:
            response = fetch_with_retries(provider, inst.yahoo_symbol, start, end)
            latest = response.bars["timestamp"].max()
            print(f"{inst.symbol:<11} {inst.yahoo_symbol:<14} ok    latest bar {latest.date()}")
        except ProviderError as exc:
            failures += 1
            print(f"{inst.symbol:<11} {inst.yahoo_symbol:<14} FAIL  {exc}")
    print(f"\n{len(selected) - failures}/{len(selected)} symbols resolved")
    return 1 if failures else 0


def _ingest(args, universe, selected) -> int:
    from sqlalchemy.orm import sessionmaker

    from app.db.session import get_engine
    from pipelines.market_data.ingest import run_ingestion
    from pipelines.market_data.snapshots import SnapshotStore

    settings = get_settings()
    start = args.start or universe.history_start
    end = args.end or datetime.now(UTC).date()
    if start > end:
        print("error: --start is after --end", file=sys.stderr)
        return 2

    session_factory = None if args.dry_run else sessionmaker(bind=get_engine())
    snapshots = None if args.dry_run else SnapshotStore(settings.data_dir)
    summary = run_ingestion(
        session_factory,
        provider=YFinanceProvider(),
        instruments=selected,
        calendar=load_calendar(args.calendar),
        snapshots=snapshots,
        start=start,
        end=end,
        dry_run=args.dry_run,
    )
    if args.json:
        print(json.dumps(summary.to_dict(), indent=2))
    else:
        _print_summary(summary)
    return 0 if summary.status == "succeeded" else 1


def _revalidate(args, selected) -> int:
    from sqlalchemy.orm import sessionmaker

    from app.db.session import get_engine
    from pipelines.market_data.revalidate import revalidate_quarantine

    summary = revalidate_quarantine(
        sessionmaker(bind=get_engine()),
        calendar=load_calendar(args.calendar),
        symbols=[i.symbol for i in selected] if args.symbols else None,
        dry_run=args.dry_run,
    )
    run = "dry run (nothing written)" if summary.dry_run else f"run {summary.run_id}"
    print(f"Quarantine revalidation, {run}\n")
    header = (f"{'symbol':<11} {'checked':>7} {'released':>8} {'supersed':>8} {'invalid':>7} "
              f"{'in-prog':>7} {'dup':>4}")
    print(header)
    print("-" * len(header))
    for r in summary.instruments:
        print(f"{r.symbol:<11} {r.checked:>7} {r.released:>8} {r.superseded:>8} "
              f"{r.still_invalid:>7} {r.kept_in_progress:>7} {r.kept_duplicate:>4}")
    print("-" * len(header))
    print("total       " + "  ".join(f"{k}={v}" for k, v in summary.totals().items()))
    remaining: dict[str, int] = {}
    for r in summary.instruments:
        for reason, n in r.remaining_reasons.items():
            remaining[reason] = remaining.get(reason, 0) + n
    if remaining:
        print(f"\nStill open, by reason: {dict(sorted(remaining.items()))}")
    return 0


def _print_summary(summary) -> None:
    print(DISCLAIMER)
    run = "dry run (nothing written)" if summary.dry_run else f"run {summary.run_id}"
    print(f"{run}: {summary.status}  range {summary.start} .. {summary.end}\n")
    header = (f"{'symbol':<11} {'fetched':>7} {'accept':>7} {'reject':>6} {'new':>6} "
              f"{'revised':>7} {'same':>6} {'latest':<10} {'missing':>7} {'stale':<5}")
    print(header)
    print("-" * len(header))
    for r in summary.instruments:
        if r.status == "failed":
            print(f"{r.symbol:<11} FAILED: {r.error}")
            continue
        stale = "?" if r.stale is None else ("yes" if r.stale else "no")
        if r.stale and not r.calendar_known:
            stale += "*"
        missing = "" if r.missing_sessions is None else str(r.missing_sessions)
        print(f"{r.symbol:<11} {r.fetched:>7} {r.accepted:>7} {r.rejected:>6} {r.inserted:>6} "
              f"{r.revised:>7} {r.unchanged:>6} {r.latest_session or '-':<10} {missing:>7} "
              f"{stale:<5}")
    totals = summary.totals()
    print("-" * len(header))
    print("total       " + "  ".join(f"{k}={v}" for k, v in totals.items()))

    details = [r for r in summary.instruments
               if r.status == "ok" and (r.reject_reasons or r.missing_sessions
                                        or r.missing_from_provider or r.quarantine_superseded
                                        or r.retracted)]
    if details:
        print("\nDetails:")
    for r in details:
        if r.reject_reasons:
            print(f"  {r.symbol}: quarantined {r.reject_reasons} "
                  f"(new {r.quarantine_new}, already known {r.quarantine_seen})")
        if r.retracted:
            print(f"  {r.symbol}: {r.retracted} stored bars retracted (now fail a rule; kept, "
                  "no longer current)")
        if r.quarantine_superseded:
            print(f"  {r.symbol}: {r.quarantine_superseded} quarantined rows superseded by a "
                  "valid bar")
        if r.missing_sessions:
            print(f"  {r.symbol}: {r.missing_sessions} missing sessions ({r.missing_check_basis}),"
                  f" first: {', '.join(r.missing_sample)}")
        if r.missing_from_provider:
            print(f"  {r.symbol}: {r.missing_from_provider} stored bars no longer returned by "
                  "the provider (kept, not deleted)")
    if summary.calendar_conflicts:
        print("\nOfficial sessions where most instruments have no valid bar "
              "(holiday missing from the calendar, or a provider-wide gap):")
        for c in summary.calendar_conflicts:
            print(f"  {c['date']}: {c['instruments_with_bars']}/{c['instruments_active']} "
                  "instruments have a bar")
    if any(r.stale and not r.calendar_known for r in summary.instruments):
        print("\n* stale check used weekdays only (no official holiday list for that year); "
              "it may be a holiday.")


if __name__ == "__main__":
    sys.exit(main())
