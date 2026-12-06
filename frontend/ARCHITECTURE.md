# PartyPlay Frontend — Architecture

Companion to `BUILD_PLAN.md` (phased work) and `DEPENDENCIES.md` (stack choices).
The backend is a separate repository at `../backend` (FastAPI + PostgreSQL). This frontend
consumes its REST API only — no backend changes are made here.

## 1. System context

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  Browser (React + TypeScript)                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐       │
│  │ Public site  │  │ Booking flow │  │ Admin panel │  │ Admin auth  │       │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘       │
│         │                 │                │                │              │
│         └─────────────────┴────────────────┴────────────────┘              │
│                                   │                                         │
│                          TanStack Query (cache)                             │
│                                   │                                         │
│                          Axios HTTP client                                  │
│                                   │                                         │
└───────────────────────────────────┼─────────────────────────────────────────┘
                                    │ HTTPS JSON /api/v1
                                    │ credentials: include (admin only)
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  PartyPlay API (FastAPI)  — see backend/docs/ARCHITECTURE.md                │
│  /api/v1  ·  /health  ·  /health/ready                                      │
└─────────────────────────────────────────────────────────────────────────────┘
```

- **Single origin in dev**: Vite dev server proxies `/api` to the backend (`http://localhost:8000`).
- **Two origins in prod**: frontend (CDN) calls `https://api.partyplay.co.ke/api/v1`; CORS is
  whitelisted by `CORS_ORIGINS` on the backend.
- **No SSR / no SEO beyond meta tags** for the launch scope. If SEO becomes a requirement,
  re-evaluate Next.js (see § 9).

## 2. Project layout

```
frontend/
├── index.html
├── vite.config.ts
├── tsconfig.json
├── package.json
├── .env.example
├── public/
│   ├── favicon.ico
│   └── robots.txt
├── src/
│   ├── main.tsx                 # React root, providers
│   ├── App.tsx                  # Router + layout
│   ├── routes/                  # Route components (file-based-ish)
│   │   ├── index.tsx            # Home
│   │   ├── equipment/
│   │   │   ├── index.tsx        # Catalogue
│   │   │   └── [id].tsx         # Item detail
│   │   ├── packages/
│   │   │   ├── index.tsx
│   │   │   └── [id].tsx
│   │   ├── offers.tsx
│   │   ├── book.tsx             # Booking form (quote → create)
│   │   ├── lookup.tsx           # Customer booking lookup
│   │   ├── admin/
│   │   │   ├── login.tsx
│   │   │   ├── dashboard.tsx
│   │   │   ├── bookings/
│   │   │   ├── equipment/
│   │   │   ├── packages/
│   │   │   ├── offers/
│   │   │   ├── transport/
│   │   │   └── settings/
│   ├── components/
│   │   ├── ui/                  # Button, Input, Card, Modal, Toast, …
│   │   ├── layout/              # Header, Footer, Container
│   │   ├── equipment/           # EquipmentCard, EquipmentGrid
│   │   ├── calendar/            # AvailabilityCalendar
│   │   └── booking/             # BookingForm, BookingSummary, PaymentPanel
│   ├── api/
│   │   ├── client.ts            # Axios instance + interceptors
│   │   ├── types.ts             # Zod schemas + TS types (mirrors backend Pydantic)
│   │   ├── public.ts            # Public endpoints
│   │   ├── admin.ts             # Admin endpoints (auth required)
│   │   └── hooks/               # TanStack Query hooks per resource
│   ├── stores/
│   │   ├── auth.ts              # Admin session store (Zustand)
│   │   └── booking.ts           # Draft booking store (Zustand, persisted)
│   ├── lib/
│   │   ├── money.ts             # Money formatting (KES, 2 decimals)
│   │   ├── dates.ts             # Inclusive-date helpers
│   │   ├── idempotency.ts       # Idempotency-Key generation
│   │   └── errors.ts            # Backend error → user message
│   ├── styles/
│   │   └── globals.css          # Tailwind entry
│   └── i18n/                    # Optional: English only at launch
├── tests/                       # Vitest + Testing Library
└── e2e/                        # Playwright (optional, later)
```

## 3. Data contracts

### 3.1 Base URL & versioning

- **Base**: `import.meta.env.VITE_API_BASE_URL` (default `/api/v1`).
- **Legacy**: `/api/*` still answers but is deprecated — never use in new code.
- **Versioning**: backwards-compatible additions within `/api/v1`; breaking changes ship as
  `/api/v2`.

### 3.2 Error shape

Every error — including 404, 405, 422, 429, 500 — returns:

```json
{ "detail": "...", "code": "machine_code", "request_id": "uuid" }
```

Validation errors add `errors: [{ "field": "...", "message": "..." }]`. Stock problems add
`shortages: [...]`. The HTTP status code is also set.

**Frontend rule**: never inspect `detail` for logic; branch on `code`. Always surface
`request_id` in any "something went wrong" message so support can trace it.

### 3.3 Lists

```json
{ "items": [...], "total": 123, "limit": 50, "offset": 0 }
```

Query params: `?limit=` (1-200, default 50), `?offset=` (default 0), plus resource-specific
filters (`q`, `category`, `sort`, `status`, `start`, `end`, `age_category`, `active`).

TanStack Query maps this to `{ items, total, limit, offset }` and drives pagination.

### 3.4 Money

JSON **numbers** with 2 decimals (e.g. `3500.0`), currency in `currency` field (default `KES`).
Format on the client with `Intl.NumberFormat('en-KE', { style: 'currency', currency: 'KES' })`.

**Never treat money as a string.** (The backend explicitly chose numbers; see API-14.)

### 3.5 Dates

- ISO `YYYY-MM-DD` for dates; UTC ISO-8601 for timestamps.
- Rental days are **inclusive**: a booking 10–12 Nov holds the 10th, 11th and 12th.
- One booking ending on the 12th and another starting on the 13th are back-to-back.
- Use `date-fns` for date arithmetic; never `date.today()`-equivalent in JS.

### 3.6 Updates

`PATCH` with only the fields that change. `PUT` is accepted as an alias but we always send `PATCH`.

### 3.7 Request id

Send `X-Request-ID` if you want to correlate, or let the backend generate one. It is
returned in the response header and in every error body. Store it in Sentry breadcrumbs.

### 3.8 Caching

Public catalogue GETs carry `ETag` / `Cache-Control`; send `If-None-Match` for 304.
Availability, bookings and admin endpoints are never cached — TanStack Query should set
`staleTime: 0` for those.

## 4. Authentication

### 4.1 Admin (cookie + CSRF)

`POST /auth/login { email, password, otp? }` returns `{ access_token, expires_at, csrf_token }`
**and** sets an HttpOnly session cookie.

- **Bearer mode**: send `Authorization: Bearer <access_token>`. No CSRF concerns. Use this for
  server-side or non-browser contexts.
- **Cookie mode (recommended for the admin panel)**: the browser sends the cookie automatically.
  For `POST / PATCH / PUT / DELETE` also send `X-CSRF-Token: <csrf_token>` (also in the
  readable `pp_csrf` cookie) from an allowed origin, or you get `403 csrf_failed`.
  Use `fetch(..., { credentials: 'include' })` or Axios `withCredentials: true`.

- `POST /auth/logout` ends the session now; `/auth/logout-all` ends all; changing the
  password signs out other devices.
- Roles: `owner` (everything, incl. `/admin/admins`) and `staff` (everything else in `/admin`).

### 4.2 Customer (no login)

Customers identify themselves with **booking reference + phone number**, sent in the **body**
of a POST request (never in the URL). Endpoints:

- `POST /bookings/lookup { reference, phone }`
- `POST /bookings/cancel { reference, phone, reason? }`
- `POST /bookings/reschedule { reference, phone, start_date, end_date }`
- `POST /bookings/pay/mpesa { reference, phone, amount?, mpesa_phone? }`

Wrong guesses are rate-limited per IP and per phone.

### 4.3 CSRF helper (cookie mode)

```ts
// lib/csrf.ts
export function getCsrfToken(): string | null {
  // Readable cookie set by the backend
  const match = document.cookie.match(/(?:^|;\s*)pp_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : null;
}
```

Axios interceptor adds `X-CSRF-Token` header when present.

## 5. HTTP client

One Axios instance (`api/client.ts`):

```ts
const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api/v1',
  withCredentials: true,           // admin cookie auth
  headers: { 'Content-Type': 'application/json' },
});

// Request interceptor: attach CSRF token for cookie-auth writes
api.interceptors.request.use((config) => {
  if (config.method && !['get', 'head', 'options'].includes(config.method)) {
    const csrf = getCsrfToken();
    if (csrf) config.headers['X-CSRF-Token'] = csrf;
  }
  return config;
});

// Response interceptor: normalize errors, capture request_id for Sentry
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const body = err.response?.data;
    const apiError = {
      status: err.response?.status ?? 0,
      code: body?.code ?? 'network_error',
      detail: body?.detail ?? err.message,
      requestId: body?.request_id ?? err.response?.headers['x-request-id'],
      errors: body?.errors,
      shortages: body?.shortages,
    };
    return Promise.reject(apiError);
  }
);
```

## 6. State management

- **Server state**: TanStack Query (React Query) — all API data, caching, refetching,
  pagination, mutations.
- **Client state**: Zustand — admin auth session, draft booking form (persisted to
  `localStorage` so a refresh doesn't lose the basket).
- **Form state**: React Hook Form + Zod resolvers — keeps forms fast and validated.
- **URL state**: React Router search params — filters, pagination offset, selected dates.

## 7. Routing (React Router v6)

Public routes:
- `/` — Home (hero, featured equipment, packages by age, offers, social bar)
- `/equipment` — Catalogue (search, filter, sort, pagination)
- `/equipment/:id` — Item detail + availability calendar + WhatsApp chat button
- `/packages` — Packages by age group
- `/packages/:id` — Package detail + availability
- `/offers` — Current offers
- `/book` — Booking flow (quote → create, with Idempotency-Key)
- `/lookup` — Customer booking lookup
- `/transport` — Transport contacts (tel: links)

Admin routes (guarded):
- `/admin/login`
- `/admin` — Dashboard (counts, revenue)
- `/admin/bookings` — List + filter + search
- `/admin/bookings/:id` — Detail + approve/reject/cancel/complete + payments
- `/admin/equipment` — CRUD
- `/admin/packages` — CRUD
- `/admin/offers` — CRUD + stats
- `/admin/transport` — CRUD
- `/admin/settings` — Site settings + blackout dates + upload signature
- `/admin/team` — Admin accounts (owner only)
- `/admin/system/integrity` — Integrity check

## 8. Key screens & data flow

### 8.1 Equipment catalogue

- `GET /equipment?limit=…&offset=…&q=…&category=…&min_price=…&max_price=…&sort=…`
- Paginated grid with `Load more` or numbered pagination.
- `GET /equipment/categories` for the filter dropdown.
- ETag caching: TanStack Query `staleTime: 60s` for catalogue (public GETs are cacheable).

### 8.2 Item detail + availability calendar

- `GET /equipment/:id`
- `GET /equipment/:id/availability?start=…&end=…` (default: today → +60 days)
- Calendar component renders available units per day; grey out 0-available days.
- `GET /equipment/:id/whatsapp-link` for the chat button (hide when `whatsapp_link === ""`).

### 8.3 Package detail + availability

- `GET /packages/:id`
- `GET /packages/:id/availability?start=…&end=…`
- `available_units` = complete copies that fit each day (min across items).

### 8.4 Booking flow (the core)

1. **Basket** (Zustand, persisted): list of `{ equipment_id | package_id, quantity }`.
2. **Dates**: pick start + end (inclusive). Validate `end >= start`.
3. **Quote**: `POST /bookings/quote { items, start_date, end_date, promo_code? }` → shows
   line items, discounts, tax, total. Debounce on input changes.
4. **Customer details**: name, phone, email, fulfilment (pickup/delivery), delivery address.
5. **Create**: `POST /bookings` with `Idempotency-Key` header (generated UUID stored in
   Zustand so a refresh/retry reuses it). On success: show reference + hold expiry countdown.
6. **Confirmation**: reference, hold expiry, next steps (pay on delivery note).

**Idempotency-Key lifecycle**: generate once per booking attempt; clear after success or
explicit cancel. On network error, retry with the same key → backend returns the original
booking (`200` + `Idempotent-Replay: true`).

### 8.5 Customer self-service

- `POST /bookings/lookup { reference, phone }` → `BookingPublicOut`.
- Show status, dates, items, total, paid, balance, payment_status.
- Cancel: `POST /bookings/cancel` (only if not within cutoff).
- Reschedule: `POST /bookings/reschedule` (same number of days only).

### 8.6 Admin panel

- **Login**: `POST /auth/login` → store `csrf_token` in Zustand (also in `pp_csrf` cookie).
  Use cookie mode (`withCredentials: true`).
- **Dashboard**: `GET /admin/dashboard` → counts, revenue, recent bookings.
- **Bookings list**: `GET /admin/bookings?status=…&start=…&end=…&q=…&sort=…` (paginated).
- **Booking detail**: `GET /admin/bookings/:id` → approve/reject/cancel/complete + payments.
- **Payments**: record manual, pay-on-delivery, void, refund.
- **CRUD**: equipment, packages, offers, transport, settings, blackout dates, team (owner only).
- **Calendar**: `GET /admin/bookings/calendar?start=…&end=…` → events for calendar view.
- **Integrity**: `GET /admin/system/integrity`.

### 8.7 Availability calendar component

Reusable component used on item detail, package detail, and booking form:

- Props: `equipmentId?`, `packageId?`, `start`, `end`, `onSelect?`.
- Fetches availability; renders a month grid; disables 0-available days.
- For batch (booking form with multiple items): use `GET /equipment/availability?equipment_ids=…`.

## 9. Build tooling

- **Vite** — dev server + production build. Fast HMR.
- **TypeScript** — strict mode, `noUncheckedIndexedAccess`.
- **Tailwind CSS** — utility-first styling. Component library: shadcn/ui (Radix primitives + Tailwind).
- **ESLint** + **Prettier** — code quality.
- **Vitest** + **Testing Library** — unit/integration tests.
- **Playwright** — E2E (optional, later phase).

## 10. Environment variables

```
VITE_API_BASE_URL=/api/v1
VITE_APP_NAME=PartyPlay
VITE_SENTRY_DSN=                    # optional
```

In dev, Vite proxies `/api` → `http://localhost:8000`.

## 11. Non-functional requirements

- **Accessibility**: WCAG 2.1 AA baseline (keyboard nav, focus rings, ARIA labels).
- **Responsive**: mobile-first; breakpoints at 640/768/1024/1280.
- **Performance**: lazy-load routes; code-split admin bundle; image lazy loading with
  `loading="lazy"` and `srcset`.
- **Offline**: not required at launch; service worker optional later.
- **Error boundaries**: top-level + per-route; capture to Sentry.
- **Loading states**: skeleton loaders, not spinners alone.

## 12. What we deliberately do NOT build (matches backend decisions)

- Customer accounts / login (deferred — see `docs/DECISIONS.md`).
- In-app chat (Path B deferred; WhatsApp button only).
- Driver tracking, reports/analytics (later).
- SSR / SEO beyond meta tags (re-evaluate if needed).
- Dark mode (not in scope; can add later).
