# Deployment

## Option A: Docker Compose on one server
```bash
cp backend/.env.example backend/.env      # edit: ENVIRONMENT=prod, SECRET_KEY, passwords, CORS_ORIGINS, TRUST_PROXY_HEADERS=true ...
docker compose up -d --build              # db + api (runs migrations first) + scheduler
docker compose exec api python -m app.create_admin owner@yourdomain.com --name "Owner"
```
Put it behind HTTPS (Caddy / nginx / your host's proxy) and set `TRUST_PROXY_HEADERS=true`.

## Option B: Render / Railway
Web service from `backend/Dockerfile` (it migrates, then starts gunicorn), a managed PostgreSQL with automatic backups, and a second service/cron running
`python -m app.tasks.scheduler` (or leave `RUN_SCHEDULER=true` on a single API instance). Free plans sleep when idle, so use a paid plan for a business.

## Production checklist
- [ ] `ENVIRONMENT=prod` (the API will tell you what is still unsafe)
- [ ] `SECRET_KEY` random, 32+ characters, stored as a secret
- [ ] First admin created with a strong password; **owner** and **staff** accounts created for the team; two-factor switched on for owners
- [ ] `CORS_ORIGINS` = your real website address(es) only; `FRONTEND_URL` set
- [ ] `TRUST_PROXY_HEADERS=true` and HTTPS in front; body-size limit on the proxy as well
- [ ] Backups scheduled and a **restore drill done** (see `RUNBOOK.md`)
- [ ] SMTP configured (booking emails, password reset); Cloudinary configured
- [ ] M-Pesa (optional): sandbox tested end to end before `MPESA_ENV=production`
- [ ] Monitoring: `/health` for liveness, `/health/ready` for readiness, logs shipped somewhere, `SENTRY_DSN` if wanted

## Sizing (PERF-1)
* Start with `WEB_CONCURRENCY=2` workers per CPU core (max ~4 on a small plan). Each worker keeps its own connection pool: total connections ≈ workers × (`DB_POOL_SIZE` + `DB_MAX_OVERFLOW`). Keep that below PostgreSQL's `max_connections` (100 by default), and remember the scheduler uses a few more.
* The code is synchronous on purpose (database work dominates); scale by adding workers or instances, not threads. Instances can be added freely: locking happens in PostgreSQL and rate limits are stored in it.
* The public catalogue is cacheable (`ETag`, 30 s). Putting a CDN in front of those paths helps further.
