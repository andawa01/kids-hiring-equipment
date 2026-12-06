# PartyPlay Backend (FastAPI + PostgreSQL)

The "brain" of the PartyPlay equipment-hire website: catalogue, packages, offers, bookings that **cannot overlap beyond your stock**, payments (manual and M-Pesa),
admin area with roles, audit log, and background jobs.

```
backend/     the API (app/, alembic/, tests/, Dockerfile, requirements*.txt, pyproject.toml)
docs/        START HERE: GAP_RESOLUTION.md, ARCHITECTURE.md, API_CONTRACT.md, CONFIGURATION.md, DEPLOYMENT.md, RUNBOOK.md, ADR/
scripts/     backup.sh, restore.sh
docker-compose.yml   db + api + scheduler          .github/workflows/ci.yml   lint, types, migrations, tests
```

## Run it (Docker)
```bash
cp backend/.env.example backend/.env
docker compose up --build
docker compose exec api python -m app.seed --demo           # first admin + sample data (dev only)
```
Open http://localhost:8000/docs (docs are hidden when `ENVIRONMENT=prod`).

## Run it (without Docker)
```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
cp .env.example .env              # point DATABASE_URL at PostgreSQL
alembic upgrade head && python -m app.seed --demo
uvicorn app.main:app --reload
```

## Test it
```bash
cd backend
pytest                                       # SQLite, fast
PARTYPLAY_TEST_PGSERVER=1 pytest             # real PostgreSQL incl. race-condition tests
ruff check app tests && mypy app             # quality gates (CI runs these too)
```
Status of every item in the review: **docs/GAP_RESOLUTION.md**.

## Frontend

A React + TypeScript + Vite frontend lives in `frontend/`. See `frontend/ARCHITECTURE.md`, `frontend/BUILD_PLAN.md`, and `frontend/DEPENDENCIES.md`.

```bash
cd frontend
npm install
npm run dev     # http://localhost:5173 (proxies /api → http://localhost:8000)
```
