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

## Deviations from the spec's layout (to approve or revisit)

- No root `Dockerfile` yet: the project owner uses a native PostgreSQL install, and the app has
  nothing to containerise yet.
- `broker_adapters/base.py` is not created: no broker is selected, and the spec defers this.
- `ml/` and `pipelines/` sit at the repo root while the only Python package config is
  `backend/pyproject.toml`. Before Phase 2/3 imports them from the backend, decide whether to add a
  root-level package config or install them as additional packages.
- GitHub Actions CI is not set up yet (the spec lists it under tooling, not Phase 1).

## Request flow (current)

`Request -> RequestContextMiddleware (request ID, access log) -> router -> handler`.
Unhandled errors are converted to the error contract by `app/core/errors.py`.
