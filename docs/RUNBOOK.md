# Runbook

## Backups (do this before anything else)
```bash
DATABASE_URL=postgresql://user:pass@host/partyplay ./scripts/backup.sh /var/backups/partyplay     # keeps 14 days
# cron, every night at 02:15:   15 2 * * *  DATABASE_URL=... /path/scripts/backup.sh /var/backups/partyplay
```
Managed PostgreSQL (Render, Railway, Neon...) also has its own automatic backups: keep both.

## Restore drill (practise it every quarter, on a scratch database)
```bash
createdb partyplay_scratch
DATABASE_URL=postgresql://user:pass@host/partyplay_scratch ./scripts/restore.sh backups/partyplay-<date>.dump
cd backend && DATABASE_URL=...scratch alembic current         # should print the latest revision (0002 (head))
```
This was rehearsed during development: after restoring, row counts matched exactly and the schema was at head.
**Real disaster:** restore into a NEW database, check it, point `DATABASE_URL` at it, restart.

## Releasing a change
1. CI green (lint, types, migrations, tests). 2. Take a backup. 3. Deploy: the container runs `alembic upgrade head` before starting.
4. Check `/health/ready` and the logs. **Rollback:** deploy the previous image; if the migration must be undone: `alembic downgrade -1`
   (migration 0002 is reversible; take the backup first because downgrading drops the new tables and columns).
Write new migrations so the *old* code still works with the *new* schema for one release (add columns before using them; remove them in a later release).

## When something looks wrong
| Symptom | Look at |
|---|---|
| Booking emails not arriving | logs: `EMAIL (not sent, SMTP not configured)` means `SMTP_HOST` is empty |
| Holds not expiring / rentals not completing | is the scheduler running? `docker compose logs scheduler`; one run: `python -c "from app.tasks.scheduler import sweep_once; print(sweep_once())"` |
| "Too many attempts" for an owner | wait `Retry-After`, or clear: `DELETE FROM rate_events WHERE bucket LIKE 'login:%';` |
| Suspected overbooking | `GET /api/v1/admin/system/integrity` (also logged daily as `INTEGRITY:`) |
| Customer paid by M-Pesa but nothing shows | `payments` table: find the `checkout_request_id`; callbacks are logged (`mpesa callback:`); record it manually from the M-Pesa statement if needed |
| Slow requests | logs: `slow query NNN ms:` lines show the SQL; check `/health/ready` and the connection count |
| Who changed this? | `GET /api/v1/admin/audit-log?entity=equipment&entity_id=3` |
| Lost owner access | on the server: `python -m app.create_admin owner@x.com` (updates the password and signs out old sessions) |

## Routine
Daily jobs (automatic): integrity check, anonymise old customers, purge expired tokens/keys/rate counters. Monthly: dependency updates (change versions in
`requirements.txt`, run the test-suite). Quarterly: restore drill.
