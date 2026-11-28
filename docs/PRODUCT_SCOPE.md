# PartyPlay — Product Scope Gap Analysis

**Date:** 2026-11-28
**Scope:** Kids play-equipment hiring website (10 client requirements) vs. the current backend in `backend/`
**Status of this repo:** API only. The customer-facing site is a **separate frontend repository**; every
requirement below is split into *backend* work (this repo) and *frontend* work (other repo) so nothing
silently falls between the two.

This document answers one question: **given the client's 10 requirements, what exists, what is missing,
and what has to be built?** The sequencing, estimates and acceptance criteria live in
[`BUILD_PLAN.md`](./BUILD_PLAN.md). The pre-existing technical debt inventory (security, ops, scale) is
in [`GAP_ANALYSIS.md`](./GAP_ANALYSIS.md) and is referenced here by its IDs (`SEC-*`, `BOOK-*`, …).

---

## 1. Scorecard

| # | Client requirement | Backend today | Verdict |
|---|---|---|---|
| 1 | Equipment section | List/detail/filter endpoints, seed data | **Half done** — display data exists, browse UX does not |
| 2 | Services/packages by age group, editable | `packages` model + list endpoint | **Half done** — no way to edit a package |
| 3 | Editable price tag per equipment | `price_per_day` + admin `PUT /equipment/{id}` | **Done (backend)** |
| 4 | Customer chat box | — | **Not started** |
| 5 | Order button; no double orders | Booking engine + idempotency + inventory guard | **API done** — needs live stock display + frontend order UI |
| 6 | Advance bookings + calendar | Availability calendar (per item) | **Half done** — no package availability, no booking rules |
| 7 | Social media links | `site_settings` + public settings endpoint | **Half done** — no admin editor, empty values |
| 8 | Transportation / driver & boda contacts + call | `transport_providers` + list endpoint | **Half done** — no admin editor |
| 9 | Packages for multiple items, editable price | Same as #2, bookable with price snapshot | **Half done** — no CRUD, no preview |
| 10 | Available offers, editable | `offers` model + active-offer list | **Half done** — never applied to price, no editor |

**Reading of the scorecard:** the *engine room* is built (catalogue, availability, holds, approvals,
pricing snapshots) but the **admin editing surface** — the thing requirements 2, 3, 7, 8, 9 and 10
repeatedly ask for — is almost entirely missing. That is the single highest-leverage gap in the project.

---

## 2. What the backend already provides

21 routes under `/api/v1` (see `GAP_ANALYSIS.md` Appendix A for the full table):

**Public/customer**

| Route | Purpose |
|---|---|
| `GET /equipment` (`?category=`) | Active equipment, alphabetical |
| `GET /equipment/{slug}` | One item by slug |
| `GET /equipment/{id}/availability?from=&to=` | Per-day remaining units, max 120-day range |
| `GET /packages` (`?age_category=`) | Active packages + their item list |
| `GET /offers` | Active offers inside their date window |
| `GET /transport` | Active drivers/bodas |
| `GET /settings/public` | Whitelisted social/business settings |
| `POST /bookings` | Create booking (hold) |
| `GET /bookings/{reference}?phone=` | Customer lookup |

**Admin (cookie `pp_admin`, JWT)**

| Route | Purpose |
|---|---|
| `POST /auth/login`, `POST /auth/logout`, `GET /me` | Session |
| `GET /bookings` (`?status=`) | Booking queue |
| `POST /bookings/{id}/approve` \| `reject` \| `cancel` | Lifecycle |
| `GET /equipment`, `POST /equipment`, `PUT /equipment/{id}` | Catalogue + **price editing** |
| `PUT /inventory/{equipment_id}` | Stock levels |

**Domain model already in place:** `equipment`, `equipment_inventory`, `packages`, `package_items`,
`offers`, `transport_providers`, `site_settings`, `customers`, `bookings`, `booking_items`,
`booking_packages`, `booking_status_history`, `payments`, `admins`.

**Behaviour that already satisfies parts of the scope:**

- **No double orders (#5).** Availability is computed from *peak daily usage* and checked under
  `SELECT … FOR UPDATE` on the inventory rows; approved bookings and unexpired pending holds both
  consume stock. `POST /bookings` takes a hold, `approve` re-checks excluding the booking's own hold.
  Covered by real multi-threaded tests.
- **Packages expand into equipment (#2, #9).** A package booking reserves each constituent item and
  snapshots the package price, so later price edits never rewrite history.
- **Prices are snapshotted (#3).** `booking_items.unit_price_snapshot` / `booking_packages.unit_price_snapshot`
  mean an admin price change only affects future bookings — correct, and worth telling the client.
- **Calendar data exists (#6).** `remaining_by_day()` returns per-date availability; the endpoint is the
  data source a frontend calendar needs.

---

## 3. Requirement-by-requirement gaps

Each requirement lists **what is missing**, then **who builds it** and the **existing gap IDs** it
inherits. Nothing here is fixed yet; this is the work list.

### 3.1 Equipment section (#1)

| Missing | Layer | Notes / refs |
|---|---|---|
| Equipment grid/list page with images, price and availability | Frontend | — |
| Image **upload** (Cloudinary signed upload). Today `image_url` is a bare string an admin must host elsewhere | Backend | README roadmap; no upload route exists |
| Pagination, search (`q`), sort, and an `active` toggle for admins | Backend | `API-1`, `API-8` |
| Availability surfaced *in the list* (e.g. "3 left on 12 Dec") so cards are not misleading | Backend | today it needs one extra request per item |
| Deactivate/hide an item | Backend | **exists** (`PUT /equipment/{id}` with `is_active`) but is undocumented |
| Delete an item | — | intentionally unsupported: FKs are `RESTRICT` (`DB-8`); deactivate instead |
| Display ordering / "featured" flag | Backend | no `sort_order` column |
| Category taxonomy validation | Backend | `equipment.category` is free text (`DB-2`) |

### 3.2 Services / birthday packages by age group, editable (#2) and package pricing (#9)

| Missing | Layer | Notes / refs |
|---|---|---|
| **Admin CRUD for packages** — create, rename, edit description/price/age group, add/remove/reorder items, activate/deactivate | Backend | **biggest single gap**; `API-6`. No route exists |
| Package editor UI ("later we can be specific of what a package entails") | Frontend | depends on the above |
| Validate package contents: non-empty, active equipment only, item qty ≤ stock, price ≥ 0 | Backend | `BOOK-16`, `BOOK-2` |
| Constrain `age_category` to `kids \| teens \| youths \| adults \| elderly` | Backend | `DB-2`, `DB-3`; `AgeCategory` enum is defined but unused |
| Only one seeded package (kids). Teens/youths/adults/elderly tiers are empty | Data | `app/scripts/seed.py` |
| Package images / "what's included" bullets beyond free-text description | Backend | schema gap |
| Package availability preview (does the bundle have stock on these dates?) | Backend | **no endpoint at all** — the bundle's items are only checked at booking time |
| Clarify flat-price semantics: one flat price **per booking**, not per day | Product | `pricing.calculate_total`; must be stated in the UI |

### 3.3 Editable price tags (#3)

| Missing | Layer | Notes / refs |
|---|---|---|
| Price edit UI | Frontend | backend route exists |
| Audit trail for price/inventory changes | Backend | `DB-6` — today nothing records who changed a price |
| Currency field (`KES` is implicit) | Backend | `DB-4`, `BOOK-17` |
| Optional "per day vs per event" pricing model | Product | currently strictly per day |
| Guard: price edit while bookings are active | Backend | safe because of snapshots; no action needed, document it |

### 3.4 Customer chatbox (#4)

| Missing | Layer | Notes / refs |
|---|---|---|
| **Any messaging surface at all** — no table, no endpoint, no realtime channel | Backend + Frontend | entirely greenfield |
| Identity for a chat: customers have no accounts (booking lookup is reference + phone) | Product + Backend | needs anonymous session or phone verification |
| Admin inbox (list threads, unread counts, reply) | Backend + Frontend | — |
| Transport: WebSocket vs polling vs WhatsApp deep link | Architecture decision | see §4.1 |
| Spam/abuse: rate limits, message length caps, attachment policy | Backend | `SEC-3`, `SEC-10` |
| Persistence + retention policy for chat transcripts (PII) | Backend | `DB-9` |
| Notification when a message arrives (email/push) | Backend | no notification system exists |

### 3.5 Order button and double-order prevention (#5)

| Missing | Layer | Notes / refs |
|---|---|---|
| "Order"/"Book now" button wired to `POST /bookings` | Frontend | — |
| ~~**Idempotency** so a double-click or retry cannot create two bookings~~ | Backend | ✅ **Done 2026-11-28** — `Idempotency-Key` header, 24h TTL, concurrent-safe (`BOOK-6`) |
| Live "reserved/left" counts in listings and on the item page | Backend | needs batch availability; `BOOK-14` |
| Clear customer-facing status story: *requested → held → approved → confirmed* | Product + Frontend | `pending` ≠ confirmed; the client must know orders are **approved by staff** |
| ~~Block `PUT /inventory` from cutting stock below active holds~~ | Backend | ✅ **Done 2026-11-28** — `409 inventory_below_holds` with the blocking date (`BOOK-1`) |
| Reject approval of a lapsed hold | Backend | `BOOK-7` |
| Customer-side cancellation ("I ordered by mistake") | Backend | `BOOK-8` — admin-only today |
| Duplicate customer records under concurrency | Backend | `BOOK-4` |

### 3.6 Advance bookings + calendar (#6)

| Missing | Layer | Notes / refs |
|---|---|---|
| Calendar UI (equipment and package availability) | Frontend | — |
| Batch availability for all items in one call (calendar month) | Backend | `BOOK-14` / `PERF-3` — today it is per item, N+1 |
| **Package availability endpoint** | Backend | none exists; required for #9's calendar |
| Minimum lead time, maximum horizon, blackout/holiday dates | Backend | `BOOK-12` |
| One timezone-aware "today" everywhere | Backend | `BOOK-15` (`/offers` uses server-local date) |
| Customer reschedule | Backend | `BOOK-8` |
| Auto-complete after end date | Backend | `BOOK-9` |
| Month view cost preview (total before submitting) | Backend + Frontend | no quote endpoint; total only comes back after create |

### 3.7 Social media links (#7)

| Missing | Layer | Notes / refs |
|---|---|---|
| **Admin editor for site settings** | Backend | `API-6`; no route exists — only a seed script writes these |
| Validate/url-normalise `whatsapp`, `instagram`, `facebook`, `tiktok`, `email` | Backend | they are free-text `Text` values |
| Render footer/social bar with correct `https://` and `https://wa.me/<number>` targets | Frontend | — |
| Seeded values are **empty strings** in `app/scripts/seed.py` | Data | must be filled before launch |
| CORS allow-list for the production frontend origin | Ops | `app/main.py` defaults to `localhost:5173` only |

### 3.8 Transportation section (#8)

| Missing | Layer | Notes / refs |
|---|---|---|
| **Admin CRUD for transport providers** | Backend | `API-6`; no route exists |
| Phone validation/normalisation (reuse `normalize_ke_phone`) | Backend | model is a raw `String(20)` |
| Display ordering, service area, vehicle type, availability hours | Backend | only `area`/`type` today |
| `tel:` call button and per-provider card | Frontend | — |
| Optional: attach a transport provider to a booking / delivery fee | Product | not modelled |

### 3.9 Offers (#10)

| Missing | Layer | Notes / refs |
|---|---|---|
| **Admin CRUD for offers** | Backend | `API-6`; no route exists |
| **Apply the discount to `total_amount`** | Backend | `BOOK-10` (High, feature) — offers are currently decorative |
| Discount scope: all bookings / equipment / package / age category | Backend | no targeting columns |
| Stacking, caps, minimum spend, redemption limits, promo codes | Backend | not modelled |
| Snapshot the applied discount on the booking | Backend | needed for invoices/history |
| Show original vs discounted price | Frontend | depends on the two above |

---

## 4. Decisions the client must make

These block design work; guessing wastes build time.

1. **Chat (#4):** WhatsApp deep-link button (near-zero build, uses the number in settings, no transcripts)
   or a real in-app chat (WebSocket + admin inbox + retention policy + moderation)? Recommendation: ship
   the WhatsApp link with the rest of the site, and only build in-app chat if the client needs transcripts
   or in-site attachments.
2. **Order semantics (#5):** is "order" an instant confirmation or a **request staff approves**? The engine
   as built treats it as a 2-hour hold pending approval. If the client wants instant confirmation, holds
   must be approved automatically (and payments/deposits matter more).
3. **Pricing model (#3, #9):** per day (current) or per event? Packages are flat-per-booking; equipment is
   per day. Mixed semantics must be visible in the UI.
4. **Payments:** none exist. Deposit at order time (M-Pesa STK push) or pay on delivery? This gates `BOOK-11`.
5. **Delivery/transport fee:** is transport a courtesy directory (as modelled) or a billed add-on?
6. **Age tiers (#2):** do teens/youths/adults/elderly need genuinely different inventory (e.g. DJ, tents,
   catering), or the same equipment repackaged at a different price?

---

## 5. Cross-cutting gaps that block "done"

| Area | Gap | Refs |
|---|---|---|
| **Admin editing** | No CRUD for packages/offers/transport/settings — blocks requirements 2, 7, 8, 9, 10 | `API-6` |
| **Security** | Default `JWT_SECRET` boots in prod; no CSRF on admin writes; no login throttling; no token revocation | `SEC-1`, `SEC-2`, `SEC-3`, `SEC-4` |
| **Security** | Phone number in the query string; unbounded request arrays; no booking/chat rate limits | `SEC-5`, `SEC-10`, `SEC-12` |
| **Scale** | No pagination anywhere; 9 unindexed FKs; N+1 admin booking list; Python day-by-day availability | `API-1`, `DB-1`, `API-2`, `BOOK-14` |
| **Ops** | No app Dockerfile; unpinned deps; no scheduler for `expire_holds`; no structured logging; `/health` doesn't touch the DB | `OPS-2`–`OPS-8`, `API-11` |
| **Contract** | Decimals serialise as strings; no OpenAPI client artifact; no versioning policy | `API-14`, `CI.md` §7 |
| **Testing** | Tests use `create_all`, not migrations — now handled in CI; new endpoints still need coverage | `TEST-1`, `TEST-2` |

---

## 6. Recommended build order (summary)

1. **Admin CRUD surface** — packages (+items), offers, transport, site settings. Unlocks 5 of 10 requirements
   and is a prerequisite for every editor the client asked for.
2. **Catalogue & calendar** — pagination, batch availability, package availability, image upload, search/sort.
3. **Order-flow hardening** — idempotency, inventory-shrink guard, lapsed-hold guard, customer cancel/reschedule,
   booking rules (lead time, horizon, blackout).
4. **Offers applied in pricing** — with snapshots, so invoices stay truthful.
5. **Chat** — WhatsApp link first (or in-app chat if the client chooses it).
6. **Payments & notifications** — after the payment method is decided.
7. **Security/ops hardening** — from `GAP_ANALYSIS.md`; some of it should be *pulled forward* before launch.

Detailed tasks, effort and acceptance criteria: [`BUILD_PLAN.md`](./BUILD_PLAN.md).
