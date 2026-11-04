# Architecture notes

The full design is in `NiveshLens_Project_Specification_and_Architecture.md` (the source of truth).
This file records implementation decisions and how the repository maps to the specification.

## Style

Modular monolith. No microservices, Kubernetes, Kafka or distributed task system in the MVP.

## Phase 1 decisions

| Topic | Decision | Reason |
|---|---|---|
| Migrations location | `migrations/` at repo root, `backend/alembic.ini` points to it | Matches the spec's repository layout. Run Alembic from `backend/`. |
| Tests location | `tests/` at repo root; pytest configured in `backend/pyproject.toml` | Matches the spec; run `pytest` from `backend/`. |
| Database | Native PostgreSQL; `compose.yaml` is an optional alternative | Chosen by the project owner. |
| Health endpoints | `/health` (liveness), `/health/ready` (database check) | Spec lists `/health`; readiness added so DB failures are visible as `503`. |
| Error contract | `{"error": {"code", "message", "request_id"}}` | Implements the spec's error contract; no stack traces or input echoes. |
| Styling | Tailwind CSS v4 | One of the options named in the spec. |
| i18n | i18next with `en.json` / `hi.json` from the start | Keeps all UI text translatable. Hindi strings are an initial draft and need review. |

| Python version | Backend venv uses Python 3.13 (supported: 3.11-3.13), not 3.15 | `uvicorn[standard]` needs PyYAML, which has no Python 3.15 wheel and fails to build from source (checked 2026-10-27). Revisit when PyYAML publishes 3.15 wheels. |

## Phase 1 verification (2026-10-27, Windows 11)

Verified locally: `pytest` 14 passed; `ruff check` clean; frontend `npm test` 5 passed and
`npm run build` succeeded; `alembic upgrade head` applied `0001` on native PostgreSQL 16;
`/health` and `/health/ready` return 200; the web page loads on port 5173.

## Phase 2 decisions (market data, 2026-10-29)

| Topic | Decision | Reason |
|---|---|---|
| Import path for `pipelines/`, `ml/` | Root `pyproject.toml` (`niveshlens-pipelines`) installed editable into `backend\.venv` after the backend | Approved by the project owner. Normal imports both ways; no `sys.path` changes. |
| Data libraries | numpy, pandas `<3`, pyarrow, yfinance | Approved. pandas 3.1.0 is blocked by Windows Smart App Control on the dev machine. |
| ORM models | `backend/app/db/models/`, imported by `migrations/env.py` | One `Base.metadata` for the API and pipelines. |
| Provider boundary | `MarketDataProvider` protocol in `pipelines/market_data/providers/base.py`; yfinance is one adapter | Source can be swapped; retries live outside adapters. |
| History | Append-only `market_bars` with `revision`, `is_current`, `content_hash`; partial unique index allows one current row per session | Never overwrite revised history; re-ingestion is idempotent. |
| Prices | Yahoo split-adjusted OHLC only; no dividend-adjusted close in `market_bars` | Dividend adjustment rewrites all history on every dividend (see `docs/data_sources.md`). |
| Invalid rows | Stored in `quarantined_bars` with raw values and reason codes, once per distinct raw row (`raw_hash`), with first/last-seen run and `seen_count` (migration 0003, approved 2026-11-04) | Never dropped or corrected; reports separate new from already-known rejections. |
| Resolving quarantine | `status`: `open` → `released` (passes after a rule/calendar change; stored as a bar by `revalidate-quarantine`) or `superseded` (a valid bar for that session arrived). Rows still being sent invalid in the current run stay open. In-progress (intraday) rows are never released. | Audit trail is kept; a provider regression stays visible. |
| Raw snapshots | Parquet under `data/raw/market_data/...` + `manifest.jsonl` with SHA-256 | Reproducibility; `data/` is git-ignored. |
| Calendar | `config/nse_trading_calendar.toml`, official sources only (2026 from NSE/CMTR/71775) | No calendar dependency; see limitations in `docs/data_sources.md`. |
| Missing-session reference | Consensus of instruments (≥ 2/3 of those trading, ≥ 3 instruments) in years without an official calendar; calendar conflicts reported in covered years | Detects gaps in the indices too; replaces "NIFTY 50 sessions" as the reference. |
| Retraction | A stored bar the provider still sends unchanged but that fails a new rule is set `is_current = false` (kept) and the row is quarantined | Applied to 82 Yahoo placeholder bars (`no_trades_placeholder`). |
| Universe | `config/market_universe.toml`: top NIFTY 50 by weight, max 4 per sector, plus NIFTY 50 and SENSEX | Approved by the project owner. |
| Tests | Global fixture blocks non-local network connections | Spec: no live network in tests. |

Deferred: `corporate_actions` table; official holiday lists; Muhurat/special sessions.

## Deviations from the spec's layout (to approve or revisit)

- No root `Dockerfile` yet: the project owner uses a native PostgreSQL install, and the app has
  nothing to containerise yet.
- `broker_adapters/base.py` is not created: no broker is selected, and the spec defers this.
- GitHub Actions CI is not set up yet (the spec lists it under tooling, not Phase 1).

## Request flow (current)

`Request -> RequestContextMiddleware (request ID, access log) -> router -> handler`.
Unhandled errors are converted to the error contract by `app/core/errors.py`.
