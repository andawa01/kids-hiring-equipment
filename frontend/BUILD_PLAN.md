# Frontend Build Plan

Companion to `BUILD_PLAN.md` in the root (backend phases) and `ARCHITECTURE.md` (this repo).
Phases are **ordered by dependency** — each phase assumes the ones before it. Estimated effort is
one developer, frontend only unless stated; *S* ≤ ½ day, *M* 1–3 days, *L* > 3 days.

---

## Immediate next actions

1. **Install the stack** (Phase 0): Vite + React + TS + Tailwind + TanStack Query + Formik/ZHR + Zod.
2. **Proxies & dev setup**: Vite proxy → `http://localhost:8000`; env vars; test auth flow.
3. **Public catalogue first**: `GET /equipment` list + item detail + availability calendar. This
   yields the quickest visible win and validates pagination + money numbers + dates.
4. **Booking flow** (quote → create) — the core interactive path that validates the end-to-end
   data contract (lists, money, dates, idempotency, CSRF, auth).
5. **Admin panel** — guarded by cookie auth + CSRF; CRUD for equipment/packages/offers; dashboard.
6. **Customer self-service**: lookup / cancel / reschedule.
7. **Polish & hardening**: error boundaries, offline-ish skeletons, Sentry integration, Lighthouse.

---

## Phase 0 — Infrastructure & foundation (*M*) ✅ COMPLETE

| Task | Status | Effort | What it enables |
|---|---|---|---|
| 0.1 Install Vite + React + TypeScript + Tailwind CSS | ✅ | S | Project scaffolding, dev server, production build |
| 0.2 Install TanStack Query, React Hook Form, Zod | ✅ | S | Server-state caching + form validation + schema enforcement |
| 0.3 Install Axios + interceptors (CSRF, request_id) | ✅ | S | HTTP client with cookie auth support |
| 0.4 Set up env vars, Vite proxy to backend (`/api` → `http://localhost:8000`) | ✅ | S | Local dev flow |
| 0.5 Write `lib/money.ts`, `lib/dates.ts`, `lib/idempotency.ts` helpers | ✅ | S | Money formatting, inclusive-date arithmetic, key generation |
| 0.6 Write `api/client.ts` with interceptors (CSRF, request_id, error normalisation) | ✅ | S | Single Axios instance used everywhere |
| 0.7 Write `stores/auth.ts` (Zustand) + `stores/booking.ts` | ✅ | S | Admin session + draft booking persistence across refreshes |
| 0.8 Run `npm install`, verify `npm run dev` starts | ✅ | S | Team can run the app locally |

---

## Phase 1 — Public catalogue & discovery (*M*) ✅ Phase 1.1 complete

User-visible: homepage, equipment list, item detail, availability calendar, WhatsApp button.

| Task | Status | Effort |
|---|---|---|
| 1.1 `GET /equipment` list with pagination, search (`q`), filter (`category`), sort (`sort`), price range (`min_price`/`max_price`) | ✅ | M |
| 1.2 `GET /equipment/:id` + `GET /equipment/:id/whatsapp-link` + availability calendar component | ✅ | M |
| 1.3 `GET /equipment/categories` for filter dropdown | ✅ | S |
| 1.4 ETag caching on catalogue GETs (`If-None-Match` / 304) | ✅ | S |
| 1.5 Homepage: hero + featured equipment grid + packages by age tier | ✅ | M |
| 1.6 WhatsApp chat button visible only when `whatsapp_link !== ""` | ✅ | S |
| 1.4 ETag caching on catalogue GETs (`If-None-Match` / 304) | ✅ | S |
| 1.5 Homepage: hero + featured equipment grid + packages by age tier | ✅ | M |
| 1.6 WhatsApp chat button visible only when `whatsapp_link !== ""` | ✅ | S |

**Acceptance**: a visitor can browse the catalogue, open an item’s detail page, see the day-by-day
availability calendar, and click a ready-to-open `wa.me` link when the owner has configured a number.

---

## Phase 2 — Booking flow (quote → create) (*L*)

User-visible: `/book` page; the core interactive path.

| Task | Effort |
|---|---|
| 2.1 Quote endpoint: `POST /bookings/quote { items, start_date, end_date, promo_code? }` — returns price preview. Must expose `{ lines, subtotal, discount_total, tax, total }` as JSON numbers. | M |
| 2.2 Booking form (customer details: name, phone, email, fulfilment, delivery address). Validation: phone → Kenyan format; date inclusive; total ≤ balance if applicable. | M |
| 2.3 Generate Idempotency-Key (UUID) once; store in Zustand; send as `Idempotency-Key` header. On success, show reference + hold expiry countdown. On retry with same key, backend returns `200 + Idempotent-Replay: true`. | M |
| 2.3 POST `/bookings` with the full booking payload. Validate backend response codes: 201 (created), 200 (replayed), 422 (validation), 409 (not enough stock). | M |
| 2.4 Customer self-service: `POST /bookings/lookup` + `POST /bookings/cancel` + `POST /bookings/reschedule`. | M |
| 2.5 Display `amount_paid`, `balance`, `payment_status` on the booking confirmation. | S |
| 2.6 Add `promo_code` handling — on quote, promo code replaces automatic offers; on create, it is saved on the booking. Handle errors: `invalid_promo_code`, `promo_not_running`, `promo_not_applicable`, `promo_minimum_not_met`. | M |

**Acceptance**: a user can go from "select items + dates" → "price preview" → "enter customer details" →
"create booking" → see the reference → "cancel or reschedule if needed".

---

## Phase 3 — Admin panel (cookie auth + CSRF) (*L*)

Admin-visible: login, dashboard, CRUD for all resources.

| Task | Effort |
|---|---|
| 3.1 Admin login: `POST /auth/login` → store `pp_csrf` cookie + `csrf_token` in state. Use Axios `withCredentials: true`. | M |
| 3.2 CSRF interceptor: add `X-CSRF-Token` header for all non-GET writes; read readable `pp_csrf` cookie. | S |
| 3.3 Dashboard: `GET /admin/dashboard` → counts, recent bookings, revenue summary. | S |
| 3.4 Admin CRUD for equipment (create/edit/delete, with stock guard `409 stock_below_holds`). | M |
| 3.5 Admin CRUD for packages (create/edit/delete, bookable validation). | M |
| 3.6 Admin CRUD for offers (create/edit/delete, date windows, cap/min spend). | M |
| 3.7 Admin settings: `GET /admin/settings` (all keys) + `PATCH /admin/settings/{key}` (whitelist + validation). Handle `payment_provider` switch (`pay_on_delivery` ↔ `mpesa`). | M |
| 3.8 Admin: `GET /admin/bookings` with filters, search, pagination. | M |
| 3.9 Admin: `GET /admin/bookings/:id` + payments + status history → approve/reject/cancel/complete. | M |
| 3.10 Admin: pay-on-delivery collection `POST /admin/bookings/:id/payments/pay-on-delivery` (omit amount to settle balance; partial amounts allowed). | M |
| 3.11 Admin: refund `POST /admin/bookings/:id/payments/:payment_id/refund` (full/partial). | M |
| 3.12 Admin: M-Pesa prompts `POST /admin/bookings/:id/payments/mpesa` (needs MPESA settings configured). | L |
| 3.13 Admin: integrity check `GET /admin/system/integrity`. | S |

**Acceptance**: an owner can log in via cookie + CSRF, create/edit equipment/packages/offers, manage
bookings (approve/reject/cancel/complete), collect pay-on-delivery payments, and issue refunds.

---

## Phase 4 — Customer self-service & polish (*M*)

| Task | Effort |
|---|---|
| 4.1 Booking lookup page: `POST /bookings/lookup { reference, phone }`; show booking details (status, dates, items, total, amount_paid, balance, payment_status, refundable_amount). | M |
| 4.2 Cancel booking (respect `cancel_cutoff_hours` cutoff). Show error 409 `cancellation_closed` if within cutoff. | M |
| 4.3 Reschedule booking (same length only). Show error 422 `length_mismatch` if different length. | M |
| 4.4 Booking confirmation page / my-booking view: reference, dates, items, total, amount_paid, balance, payment_status. | M |
| 4.5 Toast/notifications for: booking received, approved, rejected, cancelled, hold expired, refund processed. | S |
| 4.6 Skeleton loaders + error boundaries on all routes. | S |
| 4.7 Lighthouse / accessibility audit (WCAG 2.1 AA). | S |

---

## Phase 5 — OpenAPI artifact & deployment prep (*S*)

| Task | Effort |
|---|---|
| 5.1 Verify `docs/openapi.json` is up to date (backend is already current). | S |
| 5.2 Generate TypeScript types from OpenAPI if desired (`openapi-generator` or `swagger-typescript-api`). | S |
| 5.3 Ensure Vite production build (`npm run build`) serves from a CDN-ready `dist/`. | S |
| 5.4 Add `sitemap.xml` and `robots.txt` for the public site (SEO baseline). | S |
| 5.5 Add `.env.example` to repo root. | S |

---

## Dependencies (Phase 0 — the full stack)

Below are the **recommended** packages, with versions pinned to what works with the current backend
and the toolchain (`ruff`, `mypy`, `pytest`, `pytest-cov`). Versions may be updated later; keep
them compatible.

### 0.1 Core

| Package | Version | Why |
|---|---|---|
| `react` | `^18.3.0` | UI library |
| `react-dom` | `^18.3.0` | DOM rendering |
| `react-router-dom` | `^6.25.0` | Routing (v6) |
| `typescript` | `^5.5.3` | Type safety |
| `vite` | `^5.3.0` | Dev server + build |
| `vitest` | `^1.6.0` | Unit/integration tests (runs in Vite) |
| `@testing-library/react` | `^14.2.0` | DOM testing |
| `@testing-library/user-event` | `^14.0.0` | Integration tests |

### 0.2 State & data

| Package | Version | Why |
|---|---|---|
| `@tanstack/react-query` | `^5.50.0` | Server-state caching, pagination, refetching, optimistic updates |
| `zustand` | `^4.5.0` | Minimal client auth + draft booking persistence |
| `react-hook-form` | `^7.52.0` | Form state + validation |
| `zod` | `^3.23.8` | Schema validation (frontend ↔ backend contract mirror) |

### 0.3 HTTP client

| Package | Version | Why |
|---|---|---|
| `axios` | `^1.7.2` | HTTP client with `withCredentials`, interceptors |
| `axios-retry` | `^3.9.0` | Retry on network errors (idempotent GETs) |
| `qs` | `^1.4.2` | Query‑string stringify if needed (backend already handles params) |

### 0.4 UI components

| Package | Version | Why |
|---|---|---|
| `@radix-ui/react-icons` | `^1.3.0` | Icon set (Radix-compatible) |
| `@radix-ui/react-dialog` | `^1.1.0` | Accessible modals |
| `@radix-ui/react-tooltip` | `^1.1.0` | Tooltips |
| `class-variance-authority` | `^0.7.0` | classNames utility |
| `clsx` | `^2.1.0` | Conditional classNames |
| `lucide-react` | `^0.425.0` | Icon set |
| `sonner` | `^1.4.0` | Beautiful toast notifications |
| `tailwindcss` | `^3.4.6` | Utility-first styling |
| `tailwind-animate` | `^1.0.0` | Tailwind animation utilities |

### 0.5 Formatting & quality

| Package | Version | Why |
|---|---|---|
| `eslint` | `^8.57.0` | Linting |
| `eslint-plugin-react` | `^7.35.2` | React-specific rules |
| `eslint-config-prettier` | `^9.1.0` | Turn off rules that Prettier handles |
| `prettier` | `^3.3.2` | Code formatting |
| `dotenv-expand` | `^11.0.0` | Expand env vars in `.env` |

### 0.6 Optional / later

| Package | Version | Why |
|---|---|---|
| `openapi-generator-cli` or `swagger-typescript-api` | — | Generate TS types from `docs/openapi.json` |
| `date-fns` | `^3.6.0` | Date arithmetic (inclusive dates, etc.) |
| `intl-number-format` | — | Money formatting on client |
| `playwright` | `^1.45.0` | E2E tests (optional, later) |
| `sentry-react` | `^8.30.0` | Error tracking (optional) |

---

## 1. Dev dependencies

| Package | Version | Run |
|---|---|---|
| `eslint` | `^8.57.0` | `npm exec eslint .` |
| `prettier` | `^3.3.2` | `npx prettier --write .` |
| `typescript` | `^5.5.3` | `npx tsc --noEmit` |
| `vite` | `^5.3.0` | `npm run dev` / `npm run build` |
| `vitest` | `^1.6.0` | `npm test` |
| `eslint-plugin-react` | `^7.35.2` | included above |
| `eslint-config-prettier` | `^9.1.0` | included above |

## 2. Scripts (package.json)

```json
{
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview",
    "test": "vitest run",
    "test:ui": "vitest run --ui",
    "lint": "eslint . --fix",
    "format": "prettier --write .",
    "typecheck": "tsc --noEmit"
  }
}
```

## 3. Proxies (Vite `vite.config.ts`)

```ts
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true, secure: false },
      '/auth': { target: 'http://localhost:8000', changeOrigin: true, secure: false },
    },
  },
})
```

In prod the frontend calls `https://api.partyplay.co.ke/api/v1` directly (CORS configured on the backend).

## 4. Accessibility checklist

- [ ] Keyboard navigation on all interactive elements
- [ ] Focus rings visible (`outline` or Tailwind `focus-visible`)
- [ ] ARIA labels on buttons, modals, forms
- [ ] Color contrast ≥ 4.5:1 (normal text), ≥ 3:1 (large text)
- [ ] Skip links on the homepage
- [ ] `pp_csrf` cookie and `X-CSRF-Token` header documented for admin writes
- [ ] Error messages announced via live region (Toast/Sonner)

## 5. What we deliberately do NOT build (frontend decisions)

- Customer accounts / login (deferred — see `docs/DECISIONS.md`).
- In-app chat (Path B deferred; WhatsApp button only).
- Driver tracking, reports/analytics (later).
- SSR / Next.js (re-evaluate if SEO becomes a requirement).
- Dark mode (not in scope; can add later).
