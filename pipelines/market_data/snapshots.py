"""Raw provider snapshots: each response is saved unchanged as Parquet before normalising.

Layout: ``<data_dir>/raw/market_data/<provider>/<interval>/<symbol>/<retrieved_at>.parquet``,
plus one line per snapshot in ``<data_dir>/raw/market_data/manifest.jsonl`` with its SHA-256.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from pipelines.market_data.providers.base import ProviderResponse

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


@dataclass(frozen=True)
class SnapshotRecord:
    path: Path
    sha256: str
    rows: int


def safe_name(symbol: str) -> str:
    """Filesystem-safe form of a provider symbol, e.g. '^NSEI' -> '_NSEI', 'M&M.NS' -> 'M_M.NS'."""
    return _UNSAFE.sub("_", symbol)


class SnapshotStore:
    def __init__(self, data_dir: Path) -> None:
        self.root = Path(data_dir) / "raw" / "market_data"

    def save(
        self, provider: str, interval: str, response: ProviderResponse, run_id: int | None
    ) -> SnapshotRecord:
        stamp = response.retrieved_at.strftime("%Y%m%dT%H%M%S%fZ")
        directory = self.root / provider / interval / safe_name(response.provider_symbol)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{stamp}.parquet"

        frame = response.raw.copy()
        frame.attrs = {}  # pandas attrs are not portable Parquet metadata
        frame.to_parquet(path, index=True)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()

        entry = {
            "run_id": run_id,
            "provider": provider,
            "interval": interval,
            "provider_symbol": response.provider_symbol,
            "retrieved_at": response.retrieved_at.isoformat(),
            "path": path.relative_to(self.root).as_posix(),
            "sha256": digest,
            "rows": len(frame),
            "request": response.request,
        }
        with (self.root / "manifest.jsonl").open("a", encoding="utf-8") as manifest:
            manifest.write(json.dumps(entry, sort_keys=True) + "\n")
        return SnapshotRecord(path=path, sha256=digest, rows=len(frame))
