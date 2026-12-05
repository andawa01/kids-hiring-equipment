# CI & Git Workflow

This repository is the **backend** of PartyPlay. The frontend lives in a separate
repository and consumes the API contract (see "Frontend contract" below).

We use **GitHub Flow**: short-lived branches → pull request → CI green → merge to `main`.

---

## 1. One-time bootstrap

CI cannot run until the repository exists on GitHub. Prepare everything locally,
push once, let the workflow report, **then** turn on branch protection.

```bash
cd ~/projects/partyplay-backend

# 1. Initialise and review what will be committed
git init -b main
git add -A
git status                      # ⚠️ backend/.env must NOT appear

# 2. Prove secrets are ignored
git check-ignore -v backend/.env          # should print a match
git status --porcelain | grep -i env || true

# 3. First commit
git commit -m "chore: initial backend import"

# 4. Create the private GitHub repo and push
gh repo create andawa01/partyplay-backend --private --source=. --remote=origin --push
# or, if the repo already exists:
# git remote add origin git@github.com:andawa01/partyplay-backend.git
# git push -u origin main
```

The first push runs `CI` on `main` (lint + types + audit + test). Wait for it to pass —
this is what registers the `lint`, `types`, `audit` and `test` check names with GitHub.

---

## 2. Protect `main` (after the first green run)

**Settings → Rules → New branch ruleset** (or *Branches → Add branch protection rule*):

- ✅ Require a pull request before merging
  - Required approvals: `1` (use `0` for a solo repo, but keep the PR requirement)
- ✅ Require status checks to pass before merging
  - Select **`lint`**, **`types`**, **`audit`** and **`test`**
  - ✅ Require branches to be up to date before merging
- ✅ Block force pushes
- ✅ Require linear history (if you squash-merge)
- ✅ Automatically delete head branches

> If the check names are missing from the dropdown, the workflow has not reported
> yet. Push a commit or open a PR, wait for a run, then configure protection.

CLI equivalent (after the first run):

```bash
gh api -X PUT repos/andawa01/partyplay-backend/branches/main/protection \
  -f 'required_status_checks[strict]=true' \
  -f 'required_status_checks[contexts][]=lint' \
  -f 'required_status_checks[contexts][]=types' \
  -f 'required_status_checks[contexts][]=audit' \
  -f 'required_status_checks[contexts][]=test' \
  -f 'enforce_admins=false' \
  -f 'required_pull_request_reviews[required_approving_review_count]=1' \
  -F 'restrictions='
```

---

## 3. Daily flow

```bash
git switch main && git pull
git switch -c feat/short-description

# ... make changes ...

cd backend
.venv/bin/ruff check .
.venv/bin/pytest

cd ..
git add -A
git commit -m "feat: short description"
git push -u origin feat/short-description
gh pr create --fill
```

Merge only when `lint` and `test` are green. Prefer **squash merge** and delete
the branch.

---

## 4. What CI checks

| Job | What it does | Why |
|---|---|---|
| `lint` | `ruff check .` | Catches unused imports, import order, real bugs (bugbear), pyupgrade |
| `types` | `mypy` (`backend/mypy.ini`, `files = app`) | Catches wrong types, missing attributes and `None` handling that tests don't exercise. Not `--strict` yet; tighten over time |
| `audit` | `pip-audit -r requirements.txt` | Fails the build when a runtime dependency has a known vulnerability |
| `test` | `alembic upgrade head` → `alembic check` → `pytest --cov=app --cov-fail-under=85` | Runs the real schema via migrations, fails on model/migration drift, runs the suite against PostgreSQL 16, and enforces a coverage floor. `REQUIRE_POSTGRES=1` makes the job **fail** instead of silently skipping the PostgreSQL-only concurrency/constraint tests |
| `gitleaks` | `gitleaks/gitleaks-action@v2` over the full history | Blocks commits that contain credentials/tokens |

The coverage floor is **85%** (current baseline is ~89%). Raise it over time as
untested paths get covered; lower it only with an explicit decision.

Key detail: tests **do not** build the schema with `create_all`; CI applies the
migrations first, so migration drift is caught (see gap `TEST-1` in
[`GAP_ANALYSIS.md`](./GAP_ANALYSIS.md)).

---

## 5. Run CI locally

```bash
cd backend
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/pip-audit -r requirements.txt

# Tests need PostgreSQL on localhost:5434 (see docker-compose.yml) and the
# TEST_DATABASE_URL in backend/.env.
docker compose -f ../docker-compose.yml up -d db
.venv/bin/alembic upgrade head
REQUIRE_POSTGRES=1 .venv/bin/pytest --cov=app --cov-report=term-missing --cov-fail-under=85

# No PostgreSQL? Use the bundled throw-away server instead:
# PARTYPLAY_TEST_PGSERVER=1 REQUIRE_POSTGRES=1 .venv/bin/pytest

# Secret scan (scans tracked git history; untracked backend/.env is ignored)
gitleaks git . --no-banner --redact -v
```

> `gitleaks dir .` also scans **untracked** files, so it will flag your local
> `backend/.env`. That is expected — use `gitleaks git .` for the same view CI has.

---

## 6. Secret hygiene (before every first push and on every PR)

```bash
# 1. Nothing secret is staged
git diff --cached --name-only | grep -E '\.env$|\.pem$|\.key$' && echo "STOP: secret staged"

# 2. Ignore rules are working
git check-ignore -v backend/.env

# 3. Optional: scan the history
gitleaks detect --source . --no-banner
```

`.env` and `.env.*` are ignored (except `.env.example`). The dev `JWT_SECRET`
that was shared during setup must be **rotated** before any deployment:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

---

## 7. Frontend contract (separate repo)

The API is the source of truth. FastAPI exposes the spec at `/openapi.json`.

- Backend CI can upload `openapi.json` as an artifact (add later).
- The frontend generates a typed client (`openapi-typescript` / `orval`) from it.
- All routes stay under `/api/v1`; breaking changes require a version bump.

This gives independent repositories without losing type safety across the boundary.

---

## 8. Notes on the security scan

- `gitleaks-action` is free for **personal** repositories. If the repo is ever
  moved under a GitHub **organization**, set a `GITLEAKS_LICENSE` secret
  (the action requires it for org accounts).
- The scan runs with full history (`fetch-depth: 0`) so a secret that was
  committed and later deleted is still caught.
- Never commit `backend/.env`; it is ignored by `.gitignore`.
- False positives go in `.gitleaksignore` at the repo root, one fingerprint per line
  (`commit:file:rule-id:line`, or `file:rule-id:line` to ignore it in every commit).
  Commit-form fingerprints are SHA-pinned, so rewriting history invalidates them.
- For a fixture that must stay in the source, prefer an inline `# gitleaks:allow` comment
  on that line: it is content-based and survives rebases.

## 9. Suggested next CI increments

Add these as separate PRs so the pipeline stays green:

1. **Build check** — `docker build` once the app Dockerfile exists (gap `OPS-3`).
2. **Contract artifact** — publish `openapi.json` for the frontend to generate its client.
