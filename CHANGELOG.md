# Changelog

## 2.0.0: production hardening
* **Security:** production start-up guards, login throttling (database-backed), token revocation, cookie sessions with CSRF, password policy, password reset, optional two-factor, admin roles and team API, security headers, HTTPS redirect, request-size and list caps, guest actions moved to POST bodies, longer references.
* **Bookings:** idempotency keys, customer cancel/reschedule, closed dates, notice/horizon rules, lapsed-hold override, stock-shrink guard, one customer per phone, reference retry, auto-complete, tax and currency, offer caps and minimum spend.
* **Payments:** payment records with status, void, unique references, idempotency; M-Pesa STK push and callback.
* **Data:** indexes on every foreign key, CHECK constraints, `updated_at` triggers, audit log, `booking_demand` table, anonymisation job. Migration `0002` upgrades existing databases (merges duplicate customers, backfills).
* **API:** `/api/v1` (old `/api` deprecated), pagination envelope, search/sort, `PATCH`, unified errors with request ids, `Location` headers, ETag caching, readiness probe.
* **Ops:** multi-stage Dockerfile, compose with scheduler, pinned dependencies, ruff + mypy + pre-commit, CI workflow, JSON logs, slow-query log, optional Sentry, backup/restore scripts, runbook.
* **Tests:** 15 → 106 tests, tests run on real migrations, concurrency tests on PostgreSQL, 95 % coverage.

## 1.0.0: first backend
FastAPI + PostgreSQL API for equipment, packages, offers, bookings with double-booking prevention, admin area, transport contacts and settings.
