# Contributing

```bash
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
pre-commit install                      # from the repo root: runs ruff on every commit
```
Before pushing (CI runs the same): `ruff check app tests && ruff format --check app tests && mypy app && pytest --cov=app`.
For the full suite including real concurrency tests: `PARTYPLAY_TEST_PGSERVER=1 pytest` (disposable PostgreSQL) or set `TEST_DATABASE_URL`.

Rules of thumb
* Business rules live in `app/services`; routers stay thin.
* Any model change needs a migration: `alembic revision --autogenerate -m "what changed"`, **read it**, then `alembic upgrade head` and `alembic check`. Test data migrations with realistic old data.
* Every bug fix gets a test that fails without the fix. Use relative dates in tests (`future(10)`), never fixed years.
* Admin changes must call `audit.add(...)` so they show in the audit log.
