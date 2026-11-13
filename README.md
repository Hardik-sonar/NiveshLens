# NiveshLens

Research platform for Indian markets (NSE/BSE): market forecasts, verified news and IPO analysis.
NiveshLens produces **research estimates, not investment advice**. Forecasts are uncertain, must be
compared against baselines, and are shown as unavailable when data or models are not reliable.

**Current status: Phase 2 (market data prototype).** The API exposes health endpoints and the web
app shows a bilingual landing page with a live backend status. Daily market data can be ingested
and validated from the command line. There is no forecasting, news or market UI yet.

## Stack

React + TypeScript + Vite + Tailwind CSS + i18next (English/Hindi) · FastAPI + Pydantic +
SQLAlchemy + Alembic · PostgreSQL · pytest · Vitest + React Testing Library.

## Prerequisites (Windows)

Python 3.11–3.13, Node.js 20+, Git, PostgreSQL 15+ (native install).

Verified on Windows 11 with Python 3.13.15, Node 26.12, npm 11.20, PostgreSQL 16.

**Python 3.15 is not supported yet.** `uvicorn[standard]` depends on PyYAML, which has no
Python 3.15 wheel and fails to build from source (checked 2026-10-27). If 3.15 is your default
`py`, create the venv with `py -3.13` (or `py -3.12`) as shown below.

## Setup

All commands are PowerShell, run from the repository root (`C:\NiveshLens`).

### 1. Environment file

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set a real password in `DATABASE_URL`. `.env` is ignored by Git. If the password
contains URL-reserved characters such as `@ : / # % ?`, percent-encode them in `DATABASE_URL`
(for example `@` becomes `%40`), or choose a password without them.

### 2. PostgreSQL role and database

```powershell
psql -U postgres
```

```sql
CREATE USER niveshlens WITH PASSWORD 'your-password-here';
CREATE DATABASE niveshlens OWNER niveshlens;
\q
```

Use the same password in `DATABASE_URL`.

### 3. Backend

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Then install the data pipelines package (repo root, same venv):

```powershell
cd ..
pip install -e .
```

If PowerShell blocks the activation script, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

- API: <http://127.0.0.1:8000> · interactive docs: <http://127.0.0.1:8000/docs>
- `GET /health`: liveness (no database access)
- `GET /health/ready`: readiness; returns `503` with a safe error body if PostgreSQL is unreachable

### 4. Frontend (second terminal)

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/health` and `/api` to the backend on port 8000.

## Market data (Phase 2 prototype)

Daily OHLCV for NIFTY 50, SENSEX and 20 NSE stocks from **yfinance, an unofficial source for
prototype/learning use only** (see [`docs/data_sources.md`](docs/data_sources.md)). The universe
is in `config/market_universe.toml`. Run from the repo root with the venv active:

```powershell
python -m pipelines.market_data list-universe
python -m pipelines.market_data verify-universe            # symbols still resolve? (no writes)
python -m pipelines.market_data ingest --dry-run           # fetch + validate, write nothing
python -m pipelines.market_data ingest                     # 2010-01-01 to today
python -m pipelines.market_data ingest --symbols NIFTY50 RELIANCE --start 2026-01-01
python -m pipelines.market_data revalidate-quarantine --dry-run   # after a calendar change
python -m pipelines.market_data revalidate-quarantine
```

Re-running is safe: unchanged bars are skipped, changed bars become new revisions. Invalid
rows go to `quarantined_bars` once (later runs count them as "already known"). After adding
official holidays or special sessions to `config/nse_trading_calendar.toml`, run
`revalidate-quarantine` to store rows that now pass. Raw responses are saved under
`data/raw/market_data/`.

## Baseline evaluation (Phase 3)

Labels, chronological walk-forward splits and naive baselines for the NIFTY 50 and SENSEX
indices. Settings (label rule, horizons, test-period start) are fixed in
`config/ml_evaluation.toml`. Data from the held-out test period (2024 onward) is never loaded.

```powershell
python -m ml.evaluation baseline-report    # writes data\reports\baseline_report_<time>.md/.json
```

## Tests and checks

```powershell
# Backend (from backend\, venv active). Tests live in tests\ at the repo root.
pytest
ruff check . ..\tests ..\migrations ..\pipelines ..\ml   # code outside backend\ too

# Frontend (from frontend\)
npm test
npm run build      # type-checks, then builds
```

Backend tests do not need PostgreSQL or the internet: migration, ingestion and readiness tests
use SQLite and fakes, and any non-local network connection fails the test. Verify PostgreSQL
itself with `alembic upgrade head` and `GET /health/ready`.

## Repository layout

```
backend/    FastAPI app (app/api, core, db, schemas, services), pyproject.toml, alembic.ini
frontend/   React + TypeScript app (src/app, pages, components, features, services, i18n)
config/     Instrument universe and NSE trading calendar (TOML)
migrations/ Alembic environment and revisions
ml/         features, labels, training, evaluation, inference, sentiment, ipo, artifacts (later phases)
pipelines/  market_data (Phase 2); news, fundamentals, ipo (later phases)
broker_adapters/  Reserved; read-only broker support is a later phase (see its README)
tests/      unit, integration, api, ml, security
docs/       architecture, data sources, model card, public-launch checklist
data/       Local datasets (ignored by Git)
```

## Conventions

- Secrets live only in `.env` (ignored). `.env.example` holds placeholders.
- Datasets and model artifacts are never committed (`data/`, `ml/artifacts/`).
- API errors use `{"error": {"code", "message", "request_id"}}` and never include stack traces.
- Every response carries an `X-Request-ID` header; logs are JSON and include the request ID.
- No live prices, news or predictions are shown without a real, timestamped source. Mock data, if
  ever used, must be labelled as mock.

## Public launch

Not allowed until data licensing, security and Indian securities-regulation reviews are complete.
See [`docs/public_launch_checklist.md`](docs/public_launch_checklist.md).
