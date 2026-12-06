# PartyPlay — Build Plan

**Date:** 2026-11-28
**Companion to:** [`PRODUCT_SCOPE.md`](./PRODUCT_SCOPE.md) (what the 10 client requirements need) and
[`GAP_ANALYSIS.md`](./GAP_ANALYSIS.md) (technical debt, IDs `SEC-*`/`BOOK-*`/`OPS-*`/`API-*`)
**Current baseline:** 21 routes, 31 tests passing, 15 tables, `alembic check` clean, CI green
(`lint` + `test --cov-fail-under=85` + `gitleaks`).

Phases here are **ordered by dependency, not by size**: each phase assumes the ones before it. Estimated
effort is one developer, backend only unless stated; *S* ≤ ½ day, *M* 1–3 days, *L* > 3 days.

---

## Phase 1 — Admin editing surface (the unlock)

**Why first:** requirements #2, #3, #7, #8, #9 and #10 all say *editable*. Every editor needs an API the
frontend can call, and none of the package/offer/transport/settings ones exist. Without this phase the
frontend has nothing to edit, and the client's core ask ("later we can be specific of what a package
entails") is impossible.

| # | Task | Refs | Effort |
|---|---|---|---|
| 1.1 | Admin CRUD for **packages**: `POST/PUT/DELETE /admin/packages`, list including inactive; item sub-resource (`POST/PUT/DELETE /admin/packages/{id}/items`) with quantity and `sort_order` | `API-6` | M |
| 1.2 | Validate package writes: non-empty items, equipment exists and is active, `price >= 0`, age category in `{kids,teens,youths,adults,elderly}` | `BOOK-16`, `BOOK-2`, `DB-2` | S |
| 1.3 | Admin CRUD for **offers** (create/update/deactivate; date-window validation `starts_on <= ends_on`) | `API-6` | S |
| 1.4 | Admin CRUD for **transport providers** (name/phone/area/type/order/active), normalising phone via `normalize_ke_phone` | `API-6` | S |
| 1.5 | Admin **site settings** endpoints: `GET /admin/settings` (all keys) + `PUT /admin/settings/{key}` with a whitelist and social-URL validation | `API-6`, §3.7 | S |
| 1.6 | ✅ Add `sort_order` and `image_url` where the UI needs ordering/art (equipment, packages, transport) + one Alembic migration | `API-8` | S |
| 1.7 | Audit log for admin mutations (price, inventory, package, offer, settings) — who/when/before/after | `DB-6` | M |
| 1.8 | Tests for every new route, including permission (401 without cookie) and validation failures | `TEST-2` | M |

**Acceptance:** an admin can create a "Teens Party" package from the API with 3 equipment items, edit its
price, deactivate it, and see the change publicly — with an audit row for each mutation. Coverage stays
≥ 85%.

**Unblocks:** frontend admin screens for #2, #3, #7, #8, #9, #10.

---

## Phase 2 — Catalogue, calendar and images (#1, #6, #9)

| # | Task | Refs | Effort |
|---|---|---|---|
| 2.1 | Pagination + `total` metadata on list endpoints (`limit`/`offset`, capped); add `q` search and `sort` | `API-1`, `API-8` | M |
| 2.2 | ✅ **Batch availability**: `GET /equipment/availability?equipment_ids=1,2,3&start=&end=` returns per-day remaining for up to 50 items from two queries (totals + indexed demand read), not per-item requests | `BOOK-14`, `PERF-3` | M |
| 2.3 | ✅ **Package availability**: `GET /packages/{id}/availability?start=&end=` — min remaining across constituent items per day | §3.2 | M |
| 2.4 | ✅ Calendar-friendly range rules: `AVAILABILITY_MAX_DAYS` (366 default) configurable; inclusive dates documented in `API_CONTRACT.md` | `API` | S |
| 2.5 | Image upload: Cloudinary signed-upload endpoint returning a URL for `image_url` | README roadmap | M |
| 2.6 | Timezone unification: single `today_in_tz()` used by offers, bookings and availability | `BOOK-15` | S |
| 2.7 | Eager-load `booking.items.equipment` in admin lists; FK indexes migration | `API-2`, `DB-1` | S |
| 2.8 | ✅ Tests: pagination edges, batch availability equivalence with single-item endpoint, package availability, range/argument failures, timezone day boundary | `TEST-2` | M |

**Acceptance:** a month-view calendar for any equipment **and any package** renders from one request per
viewport; catalogue pages are paginated; images are uploaded, not pasted.

---

## Phase 3 — Order flow that cannot double-book (#5)

| # | Task | Refs | Effort |
|---|---|---|---|
| 3.1 | ✅ **Idempotency**: accept `Idempotency-Key` on `POST /bookings`, persist key→booking, return the original result on replay; bounded TTL (24h) | `BOOK-6` | M |
| 3.2 | ✅ Guard `PUT /inventory`: reject reductions below peak held units for upcoming dates; return a 409 with the blocking date | `BOOK-1` | M |
| 3.3 | ✅ Reject/auto-expire approval of a lapsed hold | `BOOK-7` | S |
| 3.4 | ✅ Customer cancel (reference + phone) with policy rules (e.g. no cancel after approval X hours before start) | `BOOK-8` | M |
| 3.5 | ✅ Customer reschedule reusing the availability check, keeping the same reference | `BOOK-8` | M |
| 3.6 | ✅ Booking rules: minimum lead time, maximum horizon, blackout dates, max items/quantity per request | `BOOK-12`, `SEC-10` | M |
| 3.7 | ✅ Unique customer phone + `ON CONFLICT` upsert; reference-collision retry | `BOOK-4`, `BOOK-3` | S |
| 3.8 | ✅ Move customer lookup off the query string (`POST /bookings/lookup` with body) | `SEC-5` | S |
| 3.9 | ✅ Rate limit `POST /bookings` and booking lookup (per IP + per phone) | `SEC-12`, `SEC-3` | M |
| 3.10 | ✅ Tests: concurrent approve-vs-create, idempotent replay, inventory-shrink rejection, lapsed-hold approval, reschedule races | `TEST-2` | M |

**Acceptance:** 10 parallel submits of the same idempotency key produce **one** booking; an admin cannot
lower stock below a live hold; no sequence of retries, refreshes or approvals can oversell.

---

## Phase 4 — Offers actually applied (#10)

| # | Task | Refs | Effort |
|---|---|---|---|
| 4.1 | ✅ Discount evaluation: `percent`/`fixed`, date window, optional scope (category/equipment/package), min spend, cap | `BOOK-10` | M |
| 4.2 | ✅ Persist applied discount on the booking (`discounts` table or snapshot columns) + expose original/discount/total | `BOOK-10` | M |
| 4.3 | ✅ Quote endpoint (`POST /bookings/quote`) so the UI can show the total before ordering | §3.6 | S |
| 4.4 | ✅ Promo **code** entry: a code lives on an offer, stays out of automatic pricing, and is checked on quote and booking (one code at a time, case-insensitive) | — | M |
| 4.5 | ✅ Admin view: which offers were redeemed how many times (`GET /admin/offers/stats`) | — | S |
| 4.6 | ✅ Tests: stacking policy, expiry boundaries, zero/oversized discounts, snapshot immutability after an offer is edited | `TEST-2` | M |

**Acceptance:** an active 10% offer changes the booking total, the receipt keeps the old total after the
offer is edited, and the UI can show "was KES 9,000 → now KES 8,100".

---

## Phase 5 — Chat (#4)

**Gate:** decision §4.1 of `PRODUCT_SCOPE.md` (WhatsApp link vs in-app chat).

**Path A — WhatsApp deep link (recommended first).**
| # | Task | Effort |
|---|---|---|
| 5.1 | ✅ `GET /settings` returns `whatsapp_link` as `https://wa.me/<international digits>`, accepting `0712…`, `712…`, `+254…` (including `+254 0…`) and `00254…` input, rejecting unusable numbers with `422 invalid_setting`, and `""` when unset | S |
| 5.2 | ⬜ Frontend floating chat button using `GET /equipment/{id}/whatsapp-link` (prefilled `?text=` with the item name); the API side is done, only the button remains in the separate frontend repo | S (frontend) |

**Path A acceptance:** a visitor on an equipment page gets a ready-to-open `wa.me` link with the item name
prefilled (or `""`, so the button is hidden); the owner replies from WhatsApp. No chat state is stored
server-side, which is the agreed launch behaviour.

**Path B (in-app chat) is deferred** by decision A in `DECISIONS.md`: WhatsApp at launch, built-in chat later.
The admin replies from WhatsApp, so no chat tables or inbox endpoints are needed for this phase.

**Path B — in-app chat (only if transcripts are required).**
| # | Task | Effort |
|---|---|---|
| 5.3 | Schema: `chat_threads` (anonymous session or booking reference), `chat_messages` (author, body, read_at), one migration | M |
| 5.4 | Public endpoints: create thread, post message, poll/list messages (WebSocket optional; polling is enough for MVP) | M |
| 5.5 | Admin inbox: list threads, unread counts, reply, close | M |
| 5.6 | Abuse controls: message-length caps, per-session rate limit, profanity/spam guard, attachment policy | M |
| 5.7 | Retention/anonymisation job for transcripts | S |
| 5.8 | New-message notification (email first; no push infrastructure exists) | M |

**Path B acceptance (when built):** a visitor can start a conversation from an equipment page and an admin
can reply within the same session; no unauthenticated user can read another thread.

---

## Phase 6 — Payments and notifications

| # | Task | Refs | Effort |
|---|---|---|---|
| 6.1 | ✅ `payments` already carries status, provider, reference, idempotency key, callback and reconciliation fields | `DB-7` | M |
| 6.2 | ✅ **Pay-on-delivery selected** for launch; the simulated collection path is admin-only (`POST /admin/bookings/{id}/payments/pay-on-delivery`), and `payment_provider` is public/editable | — | — |
| 6.3 | ✅ `amount_paid`, `balance` and `payment_status` (unpaid/partial/paid) are on every booking and admin list; deposits work as partial payments | `BOOK-11` | M |
| 6.4 | ✅ M-Pesa callback is signature-secret-protected, idempotent and replay-safe; pay-on-delivery needs no provider callback and is simulated by 6.2 | `BOOK-11` | M |
| 6.5 | ✅ Requested/approved/rejected emails plus a customer email when a pending hold expires | — | M |
| 6.6 | ✅ Full and partial refunds per payment (`POST /admin/bookings/{id}/payments/{payment_id}/refund`) reopen the balance; voided and refunded money is excluded from revenue | — | M |
| 6.7 | ✅ Callback replay, partial payment, idempotency, rounding, refunds, hold-expiry email and revenue tests | `TEST-2` | M |

**Phase 6 acceptance:** a booking starts unpaid, the owner collects a pay-on-delivery payment (or refunds part of it),
admin totals show the correct paid/refunded/outstanding amounts, and an expired hold emails the customer.

---

## Phase 7 — Production hardening (pull forward before launch)

These come from `GAP_ANALYSIS.md`; several are **launch blockers** regardless of the feature phases.

| # | Task | Refs | Effort |
|---|---|---|---|
| 7.1 | ✅ Refuse to boot with default/short `JWT_SECRET`; `ENVIRONMENT` switch forcing secure cookies and disabling `/docs` | `SEC-1`, `OPS-2` | S |
| 7.2 | ✅ CSRF protection (double-submit token + strict Origin check) + HttpOnly session cookie; bearer requests skip CSRF | `SEC-2` | M |
| 7.3 | ✅ Login rate limiting/lockout; uniform timing for unknown emails | `SEC-3`, `SEC-8` | M |
| 7.4 | ✅ JWT revocation (`jti` denylist + per-admin `token_version`) so logout is real | `SEC-4` | M |
| 7.5 | ✅ Security headers, HTTPS redirect, restricted CORS methods/headers | `SEC-6`, `SEC-9` | S |
| 7.6 | ✅ Catch-all JSON error handler (500s return `{detail,code,request_id}`) + request IDs | `API-9`, `API-12` | S |
| 7.7 | ✅ `/health` split into liveness + readiness (`SELECT 1`, 503 on failure) | `API-11` | S |
| 7.8 | ✅ App `Dockerfile` (multi-stage, non-root, healthcheck), pinned deps, app + scheduler services in compose | `OPS-3`, `OPS-4` | M |
| 7.9 | ✅ Scheduler for `expire_holds` (compose sidecar, also in-process) | `OPS-8` | S |
| 7.10 | ✅ Structured JSON logging + optional Sentry error tracking | `OPS-7` | M |
| 7.11 | ✅ `.env` resolved to an absolute path (CWD-independent) | `OPS-1` | S |
| 7.12 | ✅ Backup/restore/rollback runbook + `scripts/backup.sh`/`restore.sh` | `OPS-9` | S |
| 7.13 | ✅ OpenAPI artifact at `docs/openapi.json` for the frontend typed client | `CI.md` §7 | S |

---

## Phase 8 — Frontend (separate repository)

Not in this repo; listed so the API work above is matched by UI work.

| Requirement | Screen | Depends on |
|---|---|---|
| #1 | Equipment grid, item detail, price tag, availability badges | Phase 2 |
| #2, #9 | Services/packages by age tier with "what's included" | Phase 1 |
| #3, #10 | Admin editors for prices and offers | Phase 1 |
| #4 | Chat button (or inbox) | Phase 5 |
| #5 | Order button, hold countdown, order status page | Phase 3 |
| #6 | Advance-booking calendar, month availability | Phase 2 |
| #7 | Footer social bar | Phase 1 |
| #8 | Transport cards with `tel:` call buttons | Phase 1 |

Also needed frontend-side: admin login screen (cookie auth, `credentials: 'include'`), and handling of
**decimals as strings** in the API contract (`API-14`).

---

## Requirement → phase matrix

| Req | 1 Admin CRUD | 2 Catalogue/calendar | 3 Orders | 4 Offers | 5 Chat | 6 Payments | 7 Hardening | 8 Frontend |
|---|---|---|---|---|---|---|---|---|
| 1 Equipment | | ● | | | | | | ● |
| 2 Packages/ages | ● | | | | | | | ● |
| 3 Price tags | ● | | | | | | | ● |
| 4 Chat | | | | | ● | | | ● |
| 5 No double orders | | | ● | | | | | ● |
| 6 Advance/calendar | | ● | ● | | | | | ● |
| 7 Social links | ● | | | | | | | ● |
| 8 Transport | ● | | | | | | | ● |
| 9 Package bundles | ● | ● | | | | | | ● |
| 10 Offers | ● | | | ● | | | | ● |

`●` = phase contributes to that requirement.

---

## Definition of done (every phase)

1. Migration added (never `create_all`); `alembic upgrade head` + `alembic check` clean.
2. Tests for the new behaviour, including the failure/conflict paths; coverage stays ≥ 85%.
3. `ruff check .` clean; `gitleaks git .` clean.
4. OpenAPI reflects the change (schemas/tags/status codes), no breaking change outside `/api/v1`.
5. Docs updated — this file, `PRODUCT_SCOPE.md` status for the affected requirement, README if setup changed.
6. No secrets, no PII in logs or query strings.

---

## Risks and sequencing notes

| Risk | Impact | Mitigation |
|---|---|---|
| Building chat or payments before the admin CRUD surface | Client's repeated "editable" ask stays unmet while effort goes into greenfield features | Phase 1 first |
| Offers applied without snapshots | Historical invoices change when an offer is edited | Snapshot discount before enabling (4.2) |
| Instant-confirmation orders | Holds, deposits and stock guarantees all change shape | Decide §4.2 before Phase 3 |
| Frontend and backend drift | Two repos, hand-written client, decimals-as-strings | Publish OpenAPI artifact (7.13), typed client generation |
| Availability logic in Python day loops | Calendar gets slow with real data | Batch SQL availability (2.2) before launch |
| `expire_holds` never runs | Lapsed holds linger in the admin queue (stock impact is safe) | Scheduler (7.9) |
| WhatsApp-only chat chosen, then transcripts demanded | Rework | Agree retention requirement up front (§4.1) |

---

## Immediate next actions (this week)

1. Confirm decisions §4.1–§4.6 in `PRODUCT_SCOPE.md` with the client.
2. Ship Phase 1.1–1.6 (packages, offers, transport, settings CRUD) — the largest visible win.
3. Pull forward 7.1, 7.6, 7.7 (default-secret guard, catch-all errors, readiness) — each under a day.
4. ~~Add 3.1 idempotency + 3.2 inventory guard~~ — done 2026-11-28 (`idempotency_keys` table +
   `peak_held_ahead()` guard). Remaining for #5: live stock counts in listings and the frontend order UI.
