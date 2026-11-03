"""Load and check the instrument universe from ``config/market_universe.toml``."""

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.core.config import REPO_ROOT

DEFAULT_UNIVERSE_PATH = REPO_ROOT / "config" / "market_universe.toml"

INSTRUMENT_TYPES = {"equity", "index"}
EXCHANGES = {"NSE", "BSE"}


class UniverseError(ValueError):
    """The universe file is missing, malformed or inconsistent."""


@dataclass(frozen=True)
class UniverseInstrument:
    symbol: str
    exchange: str
    instrument_type: str
    name: str
    yahoo_symbol: str
    sector: str | None = None
    isin: str | None = None
    weight_pct: float | None = None
    active_from: date | None = None


@dataclass(frozen=True)
class Universe:
    history_start: date
    interval: str
    max_per_sector: int
    instruments: tuple[UniverseInstrument, ...]

    def select(self, symbols: list[str] | None) -> list[UniverseInstrument]:
        """Instruments to process, indices first (they are the reference for missing sessions)."""
        chosen = list(self.instruments)
        if symbols:
            wanted = {s.upper() for s in symbols}
            known = {i.symbol.upper() for i in chosen}
            unknown = sorted(wanted - known)
            if unknown:
                raise UniverseError(f"Unknown symbols (not in universe): {', '.join(unknown)}")
            chosen = [i for i in chosen if i.symbol.upper() in wanted]
        return sorted(chosen, key=lambda i: i.instrument_type != "index")


def load_universe(path: Path = DEFAULT_UNIVERSE_PATH) -> Universe:
    try:
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UniverseError(f"Universe file not found: {path}") from None
    except tomllib.TOMLDecodeError as exc:
        raise UniverseError(f"Universe file is not valid TOML: {exc}") from None

    defaults = raw.get("defaults", {})
    selection = raw.get("selection", {})
    instruments = tuple(_parse_instrument(entry) for entry in raw.get("instruments", []))
    universe = Universe(
        history_start=defaults.get("history_start", date(2010, 1, 1)),
        interval=defaults.get("interval", "1d"),
        max_per_sector=int(selection.get("max_per_sector", 4)),
        instruments=instruments,
    )
    _check_consistency(universe)
    return universe


def _parse_instrument(entry: dict) -> UniverseInstrument:
    missing = [k for k in ("symbol", "exchange", "type", "name", "yahoo") if not entry.get(k)]
    if missing:
        raise UniverseError(f"Instrument {entry.get('symbol', '?')} is missing: {missing}")
    return UniverseInstrument(
        symbol=entry["symbol"],
        exchange=entry["exchange"],
        instrument_type=entry["type"],
        name=entry["name"],
        yahoo_symbol=entry["yahoo"],
        sector=entry.get("sector"),
        isin=entry.get("isin"),
        weight_pct=entry.get("weight_pct"),
        active_from=entry.get("active_from"),
    )


def _check_consistency(universe: Universe) -> None:
    if universe.interval != "1d":
        raise UniverseError(f"Only the daily interval is supported, got {universe.interval!r}")
    seen: set[tuple[str, str]] = set()
    sector_counts: dict[str, int] = {}
    for inst in universe.instruments:
        if inst.instrument_type not in INSTRUMENT_TYPES:
            raise UniverseError(f"{inst.symbol}: unknown type {inst.instrument_type!r}")
        if inst.exchange not in EXCHANGES:
            raise UniverseError(f"{inst.symbol}: unknown exchange {inst.exchange!r}")
        key = (inst.symbol, inst.exchange)
        if key in seen:
            raise UniverseError(f"Duplicate instrument: {inst.symbol} on {inst.exchange}")
        seen.add(key)
        if inst.instrument_type == "equity":
            if not inst.sector:
                raise UniverseError(f"{inst.symbol}: equities need a sector")
            sector_counts[inst.sector] = sector_counts.get(inst.sector, 0) + 1
    over = {s: n for s, n in sector_counts.items() if n > universe.max_per_sector}
    if over:
        raise UniverseError(f"Sector cap {universe.max_per_sector} exceeded: {over}")
