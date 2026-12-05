# Gap Analysis: resolution status (all phases)

**Read this first.** The review this responds to was written against a *different* codebase from this one (it describes UUID ids, Argon2,
cookie-only login, `/api/v1`, 20 endpoints and 31 tests; this backend started with integer ids, bcrypt, bearer tokens, `/api`, 44 endpoints and 15 tests).
So every item was **re-audited against this code** and is marked honestly:

| Mark | Meaning |
|---|---|
| ✅ **Fixed** | was a real gap here; changed, and a test proves it (test names given) |
| ✔ **Already OK** | this build already did it; verified and, where useful, strengthened |
| ➖ **Differs** | the finding does not apply as written; explained |
| 🟡 **Needs you** | built and tested as far as possible here; the last step needs your infrastructure or accounts |

**Verification run on this version:** 99 tests pass on SQLite and **106 on real PostgreSQL** (incl. race-condition tests), **95 % coverage** (gate 85 %), `ruff` and `mypy` clean,
migrations upgrade, `alembic check` (no drift), downgrade and upgrade again on both databases, production server (gunicorn, 4 processes) smoke-tested,
backup/restore drill run. Things that could **not** be run here are listed in section "Honest limits" at the bottom.

## 1. Security & authentication
| ID | Status | What was done | Proof |
|---|---|---|---|
| SEC-1 | ✅ | `ENVIRONMENT=prod` refuses to boot with the default/short `SECRET_KEY`, default admin password, insecure cookies, `*`/localhost CORS or SQLite | `test_production_refuses_default_secret_and_unsafe_settings`, live run: "REFUSED to start" |
| SEC-2 | ✅ | Cookie sessions (HttpOnly) **plus** CSRF: double-submit `X-CSRF-Token` + `Origin` check on every cookie-authenticated write. Bearer-token requests are not CSRF-able and skip it | `test_cookie_session_is_httponly_and_writes_need_csrf`, `test_bearer_requests_do_not_need_csrf` |
| SEC-3 | ✅ | Database-backed throttle: 5 failures / 15 min per email, 20 per IP, `429` + `Retry-After`; failures audited. Works across several server processes | `test_login_is_throttled_after_repeated_failures`, `test_ip_wide_login_throttle` |
| SEC-4 | ✅ | Every token has a `jti`; logout revokes it, `logout-all` and password change bump `token_version` so old tokens die | `test_logout_revokes_the_token`, `test_changing_password_signs_out_other_sessions`, `test_logout_all_devices` |
| SEC-5 | ✅ | Guest lookup/cancel/reschedule/pay use **POST with a JSON body**; the GET form was removed. Access logs never record query strings | `test_phone_numbers_never_travel_in_the_url` |
| SEC-6 | ✅ | Secure cookies by environment, HSTS, CSP, nosniff, frame-deny, referrer policy, no-store on private data, HTTP→HTTPS redirect, `/docs` off in prod | `test_security_headers_and_request_id`, live run: HSTS present, 308 to https, `/docs` = 404 |
| SEC-7 | ✅ 🟡 | Password policy (length, mix, banned words/common list, not your email), password reset by emailed one-time link, optional TOTP two-factor (RFC 6238 verified). **Not done:** online breached-password lookup (would need an external service) | `test_weak_passwords_are_rejected`, `test_forgot_and_reset_password_flow`, `test_two_factor_login`, `test_totp_matches_rfc6238_test_vector` |
| SEC-8 | ✅ | A dummy password check runs for unknown emails; identical error and code | `test_unknown_email_and_wrong_password_look_identical` |
| SEC-9 | ✅ | CORS limited to the listed origins, explicit methods and headers | `test_cors_allows_only_listed_origins_and_methods` |
| SEC-10 | ✅ | 1 MB body limit (413), caps on list sizes and text lengths. (Also set a limit on your reverse proxy.) | `test_oversized_bodies_are_rejected`, `test_list_sizes_are_capped` |
| SEC-11 | ✅ | Admin accounts API: roles `owner`/`staff`, create, edit, deactivate, reset password, `last_login_at`; cannot remove the last owner or yourself | `test_owner_manages_team_and_staff_cannot`, `test_cannot_remove_the_last_owner_or_deactivate_yourself` |
| SEC-12 | ✅ | References are 8 random characters (~1 trillion), wrong guesses throttled per IP, booking creation throttled per IP | `test_guessing_booking_references_is_throttled`, `test_booking_creation_is_rate_limited_per_ip`, `test_references_are_long_enough_to_be_unguessable` |

## 2. Booking domain
| ID | Status | What was done | Proof |
|---|---|---|---|
| BOOK-1 | ✅ | Lowering stock below what is already reserved returns `409 stock_below_holds` with the peak and date | `test_stock_cannot_be_lowered_below_what_is_already_promised` |
| BOOK-2 | ✔ ✅ | Booking a package with switched-off equipment was already refused; added `is_bookable` on packages and "package needs more units than exist" validation | `test_packages_must_be_bookable` |
| BOOK-3 | ✅ | Reference collision is caught at the database and retried (up to 5×) instead of a 500 | `test_reference_collision_is_retried` |
| BOOK-4 | ✅ | `customers.phone` is UNIQUE; upsert tolerates races | `test_one_customer_per_phone_...`, `test_the_same_new_phone_number_creates_exactly_one_customer` (PostgreSQL race) |
| BOOK-5 | ✅ | A booking never overwrites the customer: only blanks are filled; each booking keeps its own `contact_name/email` | same test |
| BOOK-6 | ✅ | `Idempotency-Key` header: a retry returns the same booking (`200`, `Idempotent-Replay`); a different body with the same key is refused; a failed attempt does not burn the key | `test_retried_request_returns_the_same_booking_not_a_duplicate`, `test_a_failed_attempt_does_not_burn_the_idempotency_key`, `test_the_same_idempotency_key_creates_exactly_one_booking`, live run (8 parallel retries → 1 booking) |
| BOOK-7 | ✅ | Approving a request whose hold ran out needs `override=true`, and availability is still re-checked | `test_lapsed_hold_can_still_be_approved_on_purpose` |
| BOOK-8 | ✅ | Customers can cancel (until `cancel_cutoff_hours` before an approved booking starts) and reschedule to dates of the **same length** (price unchanged). Changing the length still goes through the owner | `test_customer_cancel_frees_stock_and_respects_the_cutoff`, `test_customer_can_reschedule_...`, `test_two_customers_rescheduling_into_the_same_slot_only_one_wins` |
| BOOK-9 | ✅ | Job marks approved bookings `completed` after their last day | `test_finished_bookings_are_completed_automatically` |
| BOOK-10 | ✅ | Offers are applied automatically (best line offer, then best whole-booking offer), with date windows, max-discount cap, minimum spend, and tax saved on the booking. The applied offer ids are snapshotted, so `GET /admin/offers/stats` can report redemptions per offer. Offers can carry a **promo code**, which keeps them out of automatic pricing until a customer enters it | `test_price_calculation_with_offers`, `test_offer_caps_thresholds_tax_and_currency`, `test_only_the_best_matching_offer_applies_then_the_booking_offer`, `test_offer_windows_include_the_first_and_last_day`, `test_editing_an_offer_leaves_existing_bookings_frozen`, `test_offer_stats_count_only_live_bookings` |
| BOOK-11 | ✅ 🟡 | Payments: record, list, **void**, status (unpaid/partial/paid), overpayment refused, duplicate M-Pesa codes refused, idempotent. **M-Pesa STK push + callback**, callback is idempotent and secret-protected | `tests/test_payments.py` (14 tests incl. the Daraja request format via a mock transport). 🟡 not yet run against Safaricom's real sandbox |
| BOOK-12 | ✅ | Configurable minimum notice, maximum days ahead, and closed dates (admin CRUD + public `GET /closed-dates`) | `test_closed_dates_block_pickup_and_return_days`, `test_lead_time_and_booking_horizon_are_configurable` |
| BOOK-13 | ✅ (mitigated) | Row locks + CHECK constraints + the `booking_demand` table + a **scheduled integrity monitor** and `GET /admin/system/integrity` that detects any overbooking, even from raw SQL. A database-level *exclusion constraint* cannot express "N units across overlapping ranges", so detection rather than prevention is the safety net for out-of-band writes | `test_integrity_check_detects_overbooking_even_if_someone_bypasses_the_service` |
| BOOK-14 | ✅ | Availability reads one narrow indexed table and sweeps with difference arrays; no per-booking expansion | `test_availability_is_fast_and_uses_few_queries_with_hundreds_of_bookings` (600 bookings, ≤ 6 queries) |
| BOOK-15 | ✅ | Every date decision uses one timezone-aware helper (`today_local`); no `date.today()` left in `app/` | grep check, `test_*` using relative dates |
| BOOK-16 | ✅ | Package price must be > 0, items must exist and not exceed owned stock | `test_packages_must_be_bookable` |
| BOOK-17 | ✅ | `currency` on bookings and payments (default KES); configurable `tax_percent` with the tax saved on each booking | `test_offer_caps_thresholds_tax_and_currency` |

## 3. Data model & database
| ID | Status | What was done | Proof |
|---|---|---|---|
| DB-1 | ✅ | Every foreign key is indexed | `test_postgres_has_check_constraints_indexes_and_triggers` (0 unindexed) |
| DB-2 | ✅ | CHECK constraints on all status/type columns | same test; database rejects `'spaceship'` |
| DB-3 | ➖ | `age_category` is already a proper enum here | n/a |
| DB-4 | ✅ | `currency` columns | see BOOK-17 |
| DB-5 | ✅ (PostgreSQL) | `updated_at` is set by database triggers (6 tables) | same test (6 triggers) |
| DB-6 | ✅ | `audit_log` table + `GET /admin/audit-log` (actor, action, before/after, IP, request id). Secrets are never stored | `test_audit_trail_records_failed_logins_and_changes` |
| DB-7 | ✅ | Payment has status, provider, unique `(method, reference)`, unique checkout id, idempotency key, failure reason, raw callback | `tests/test_payments.py` |
| DB-8 | ✔ | By design: nothing referenced by bookings can be deleted, only switched off (`409 in_use`) | `test_equipment_with_history_cannot_be_deleted` |
| DB-9 | ✅ | Daily job anonymises customers whose last booking ended > 730 days ago, with nothing owing (`CUSTOMER_RETENTION_DAYS`) | `test_old_customers_are_anonymised_but_active_or_owing_ones_are_not` |

## 4. API design
| ID | Status | What was done | Proof |
|---|---|---|---|
| API-1 | ✅ | Every list returns `{items,total,limit,offset}`; `limit` max 200 | `test_every_list_is_paginated` |
| API-2 | ✔ | Relations are eager-loaded; query count is constant as data grows | `test_admin_booking_list_uses_a_constant_number_of_queries` |
| API-3 | ✅ | `PATCH` is the documented verb; `PUT` kept as an alias | `test_patch_and_put_both_update` |
| API-4 | ✅ | Response models everywhere | OpenAPI test |
| API-5 | ✔ | `GET /admin/bookings/{id}` with history and payments already existed | `tests/test_booking_rules.py` |
| API-6 | ✔ | Admin CRUD for equipment, packages, offers, transport, settings already existed; added closed dates, admin team, audit log | `tests/test_admin_crud_and_misc.py` |
| API-7 | ✔ | `DELETE` exists where it makes sense; bookings are cancelled, never deleted | same |
| API-8 | ✅ | `q`, `sort`, `category`, price range, `active`, `status`, dates | `test_search_filter_and_sort` |
| API-9 | ✅ | One error shape `{detail, code, request_id}` for everything, including crashes and 404/405/422; nothing internal leaks | `test_one_error_shape_everywhere`, `test_unexpected_crashes_still_return_json_with_a_request_id` |
| API-10 | ✅ | Tags with descriptions, a summary on every operation | `test_openapi_is_documented` |
| API-11 | ✅ | `/health` (alive) and `/health/ready` (database reachable, else 503) | `test_health_and_readiness` |
| API-12 | ✅ | `X-Request-ID` accepted or generated, returned, logged and stored in audit rows | `test_security_headers_and_request_id` |
| API-13 | ✅ | `Location` header on admin creates | `test_created_resources_return_a_location_header` |
| API-14 | ➖ | **Money is sent as JSON numbers here, not strings** (e.g. `3500.0`). Documented in `API_CONTRACT.md`. Check your frontend if it expects strings | `test_money_is_a_json_number` |
| API-15 | ✅ | Base URL is `/api/v1`; the old `/api/*` still works with `Deprecation`/`Link` headers; policy in `API_CONTRACT.md` | `test_old_api_prefix_still_works_but_is_marked_deprecated` |

## 5. Configuration, deployment & operations
| ID | Status | What was done |
|---|---|---|
| OPS-1 | ✅ | `.env` is found relative to the code, not the working directory |
| OPS-2 | ✅ | `ENVIRONMENT=dev|test|prod`; prod guards (see SEC-1/6) |
| OPS-3 | ✅ 🟡 | Multi-stage `Dockerfile` (non-root, healthcheck, migrations then gunicorn workers) and `docker-compose.yml` with `db` + `api` + `scheduler`. The exact start command was run here; **the image itself was not built** (no Docker in this environment) |
| OPS-4 | ✅ | `requirements.txt` pinned to the versions the tests passed with; `requirements-dev.txt` separate |
| OPS-5 | ✅ 🟡 | `.github/workflows/ci.yml`: ruff, format check, mypy, migrations + `alembic check`, tests on PostgreSQL with a coverage gate, docker build. Same commands pass locally; the workflow has not run on GitHub yet |
| OPS-6 | ✅ | `pyproject.toml` (ruff, mypy, coverage), `.pre-commit-config.yaml` |
| OPS-7 | ✅ | JSON logs with request id, access log (no query strings), slow-query log, optional Sentry (`SENTRY_DSN`). OpenTelemetry not added |
| OPS-8 | ✅ | `python -m app.tasks.scheduler` as its own container, or in-process; safe to run in several processes |
| OPS-9 | ✅ | `docs/RUNBOOK.md`, `scripts/backup.sh`, `scripts/restore.sh`; **a real backup → restore drill was run** (rows identical, DB at head) |
| OPS-10 | ✅ | Healthchecks on `db` and the API image; `depends_on: service_healthy` |
| OPS-11 | ✅ | `.env.example` rewritten, documents `TEST_DATABASE_URL` and the DB port |
| OPS-12 | ✅ | `reload_settings()` for tests and tooling |
| OPS-13 | 🟡 | `LICENSE` added as "all rights reserved"; replace with whatever you agree with the client |
| OPS-14 | ✅ | `python -m app.create_admin you@x.com --name Jane` (interactive, policy-checked) and `python -m app.seed` |

## 6. Testing
| ID | Status | What was done |
|---|---|---|
| TEST-1 | ✅ | Tests build the database with `alembic upgrade head`; `test_migrations_and_models_are_in_sync` and CI run `alembic check` |
| TEST-2 | ✅ | Every item listed under TEST-2 now has tests (JWT expiry/tamper, CSRF, throttling, pagination, shrink guard, inactive package equipment, idempotency, offers/settings, 500 shape, reference collision, customer dedupe, timezone/relative dates) |
| TEST-3 | ✅ | `pytest-cov`, **95 %** coverage, CI gate at 85 % |
| TEST-4 | ✅ | Performance test with 600 bookings |
| TEST-5 | ✅ | `tests/test_security.py` (27 tests) |

## 7. Documentation · 8. Performance
| ID | Status | What was done |
|---|---|---|
| DOC-1 | ➖ | The stale `BUILD_PLAN.md` reference does not exist in this codebase |
| DOC-2 | ✅ | `ARCHITECTURE.md` (diagrams), `API_CONTRACT.md` (examples), `CONFIGURATION.md` (every variable), `DEPLOYMENT.md`, `RUNBOOK.md`, `ADR/` (4 decisions) |
| DOC-3 | ✅ | `CONTRIBUTING.md`, `CHANGELOG.md` |
| DOC-4 | ✅ | This file replaces the roadmap list with a status per item |
| PERF-1 | ✅ | Pool size/overflow/timeout/recycle are settings; worker sizing guidance in `DEPLOYMENT.md` |
| PERF-2 | ✅ | `ETag` + `Cache-Control` and `304` on the public catalogue; availability and bookings are never cached |
| PERF-3 | ✅ | See BOOK-14 |
| PERF-4 | ✅ | PostgreSQL `statement_timeout` (15 s) and slow-query logging (> 500 ms) |

## Honest limits: what I could not do from here
1. **M-Pesa against Safaricom.** The request/response formats follow Daraja's documentation and are tested with a mock transport, but I have no Safaricom credentials. Run it in the **Daraja sandbox** first.
2. **Docker image build and GitHub Actions run.** Docker and GitHub are not available here. The commands inside them were run directly.
3. **Your hosting.** HTTPS, a real `SECRET_KEY`, your CORS origins and backups on a schedule are configuration you must do (see `DEPLOYMENT.md` checklist).
4. **The frontend** was not reviewed or changed. It must adapt to: `/api/v1`, the paginated `{items,…}` lists, `PATCH`, POST for booking lookup, money as numbers, and (if it uses cookies) the `X-CSRF-Token` header.
5. **Breached-password lookup** (HaveIBeenPwned) and **OpenTelemetry** were deliberately not added.
