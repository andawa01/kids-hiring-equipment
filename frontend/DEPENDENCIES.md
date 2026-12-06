# Frontend Dependencies — Proposed Stack

This document proposes the best dependencies for the PartyPlay frontend, based on the backend API
contract in `docs/API_CONTRACT.md` and the architecture in `ARCHITECTURE.md`.

## 1. Recommendation summary

**Core framework: React 18 + TypeScript + Vite**

- **React 18** — concurrent features, automatic batching, Suspense for data fetching; broad ecosystem.
- **TypeScript (strict)** — catches contract mismatches (money as number, dates as string, etc.) at compile time.
- **Vite** — fastest dev server + production build; native ESM; first-class React + TS support.

**Why not Next.js for now:** the backend is a separate FastAPI service; SSR is not required for the
launch scope (equipment catalog, booking form, admin panel). If SEO becomes critical, migrate to
Next.js later — the data layer (TanStack Query, Zod, Axios) ports cleanly.

## 2. Production dependencies

### 2.1 Core (framework)

| Package | Version | Why |
|---|---|---|
| `react` | `^18.3.0` | UI library |
| `react-dom` | `^18.3.0` | DOM rendering |
| `react-router-dom` | `^6.25.0` | Routing (v6, file-based routes) |

### 2.2 State & data fetching

| Package | Version | Why |
|---|---|---|
| `@tanstack/react-query` | `^5.50.0` | Server-state caching, pagination, refetching, optimistic updates. **Ideal match** for the backend’s `{items, total, limit, offset}` pagination envelope. |
| `zustand` | `^4.5.0` | Minimal client state: admin auth session + draft booking (persisted). Lighter than Redux. |

### 2.3 Forms & validation

| Package | Version | Why |
|---|---|---|
| `react-hook-form` | `^7.52.0` | Uncontrolled forms — fast, no re-render per keystroke. |
| `zod` | `^3.23.8` | Schema validation. Mirror the backend Pydantic schemas (e.g. `BookingCreate`, `EquipmentCreate`). |

### 2.4 HTTP client

| Package | Version | Why |
|---|---|---|
| `axios` | `^1.7.2` | Interceptors (CSRF token injection, request-id capture, error normalisation), `withCredentials` for admin cookie auth. |
| `axios-retry` | `^3.9.0` | Retry idempotent GETs on network errors. |

### 2.5 UI components & styling

| Package | Version | Why |
|---|---|---|
| `tailwindcss` | `^3.4.6` | Utility-first CSS; matches the backend’s Tailwind-agnostic but class-friendly design. |
| `tailwind-animate` | `^1.0.0` | Tailwind animation utilities. |
| `shadcn/ui` (copy-paste components) | — | Radix primitives + Tailwind; unstyled, accessible, copy-paste. **Not** a package — copy the components you need. |
| `@radix-ui/react-icons` | `^1.3.0` | Icon set (Radix-compatible). |
| `@radix-ui/react-dialog` | `^1.1.0` | Accessible modals (admin CRUD). |
| `@radix-ui/react-tooltip` | `^1.1.0` | Tooltips. |
| `lucide-react` | `^0.425.0` | Icon set (alternative to Radix icons). |
| `class-variance-authority` | `^0.7.0` | Variant props for components. |
| `clsx` | `^2.1.0` | Conditional classNames. |
| `sonner` | `^1.4.0` | Toast notifications (success/error/info). |

### 2.6 Date & money

| Package | Version | Why |
|---|---|---|
| `date-fns` | `^3.6.0` | Date arithmetic (inclusive dates, day difference, formatting). |
| `intl-number-format` (built-in) | — | Money formatting (`Intl.NumberFormat('en-KE', { style: 'currency', currency: 'KES' })`). No extra package needed. |

### 2.7 Error tracking (optional, later)

| Package | Version | Why |
|---|---|---|
| `@sentry/react` | `^8.30.0` | Error tracking + request-id correlation. Optional at launch. |

## 3. Dev dependencies

| Package | Version | Why |
|---|---|---|
| `vite` | `^5.3.0` | Dev server + production build. |
| `@vitejs/plugin-react` | `^4.3.0` | React fast refresh. |
| `typescript` | `^5.5.3` | Type checking. |
| `eslint` | `^8.57.0` | Linting. |
| `eslint-plugin-react` | `^7.35.2` | React-specific rules. |
| `eslint-plugin-react-hooks` | `^4.6.0` | Hooks rules. |
| `eslint-config-prettier` | `^9.1.0` | Disable rules that conflict with Prettier. |
| `prettier` | `^3.3.2` | Code formatting. |
| `vitest` | `^1.6.0` | Unit/integration tests (Vite-native). |
| `@testing-library/react` | `^14.2.0` | DOM testing. |
| `@testing-library/user-event` | `^14.0.0` | User-interaction testing. |
| `@testing-library/jest-dom` | `^6.4.0` | DOM matchers. |
| `jsdom` | `^24.1.0` | DOM environment for Vitest. |
| `playwright` | `^1.45.0` | E2E tests (optional, later phase). |
| `@playwright/test` | `^1.45.0` | Playwright test runner. |

## 4. Why these specific choices

### 4.1 TanStack Query over SWR

Both are excellent. TanStack Query wins here because:
- Built-in pagination primitives (`useInfiniteQuery`, `keepPreviousData`) match the backend’s `{items, total, limit, offset}` envelope.
- Devtools (`@tanstack/react-query-devtools`) for inspecting cache state during development.
- Mutations with `onSuccess` / `onError` callbacks make it easy to invalidate queries after create/update/delete.
- `staleTime` per query lets us cache catalogue GETs (ETag-aware) while keeping availability live.

### 4.2 Axios over fetch

- Interceptors make it trivial to inject the CSRF token on every write request and capture `X-Request-ID` for Sentry.
- `withCredentials: true` is a single config flag for admin cookie auth.
- Automatic request/response transformation (JSON parse, error normalisation) reduces boilerplate.
- `axios-retry` integrates cleanly for idempotent GET retries.

### 4.3 React Hook Form + Zod over Formik

- **Performance**: RHF uses uncontrolled inputs — no re-render per keystroke.
- **Zod integration**: `zodResolver` from `@hookform/resolvers/zod` gives type-safe validation that mirrors the backend Pydantic schemas.
- **Bundle size**: RHF is ~10kb gzipped vs Formik ~13kb; Zod is tree-shakeable.

### 4.4 Tailwind + shadcn/ui over Material-UI / Chakra

- **shadcn/ui** is copy-paste, not a dependency — you own the code, no version lock-in.
- **Radix primitives** (used by shadcn) are unstyled and accessible (WAI-ARIA compliant).
- **Tailwind** matches the backend’s class-friendly design (no CSS-in-JS overhead).
- **Bundle**: only what you copy is included; no unused components shipped.

### 4.5 date-fns over moment/dayjs

- **Tree-shakeable**: import only the functions you use (`format`, `addDays`, `differenceInDays`).
- **Immutable**: no mutation of input dates (important for inclusive-date arithmetic).
- **TypeScript**: first-class types.

## 5. What we deliberately do NOT install

- **Redux** — Zustand is sufficient for the small client state we have.
- **Formik** — React Hook Form is faster and lighter.
- **Moment.js** — deprecated, heavy, mutable.
- **Material-UI / Chakra / Ant Design** — heavy, opinionated; shadcn/ui + Tailwind is lighter and more flexible.
- **Next.js** — SSR not needed at launch; re-evaluate later.
- **GraphQL client** — backend is REST; no need.
- **Socket.io** — no real-time requirement at launch (polling is enough; backend supports polling for chat if Path B is ever built).

## 6. Installation commands

```bash
# Create the project
npm create vite@latest frontend -- --template react-ts
cd frontend

# Core
npm install react react-dom react-router-dom

# State & data
npm install @tanstack/react-query zustand

# Forms & validation
npm install react-hook-form zod @hookform/resolvers

# HTTP
npm install axios axios-retry

# UI
npm install tailwindcss tailwind-animate class-variance-authority clsx lucide-react sonner
npm install @radix-ui/react-icons @radix-ui/react-dialog @radix-ui/react-tooltip

# Dates
npm install date-fns

# Dev
npm install -D typescript eslint eslint-plugin-react eslint-plugin-react-hooks \
  eslint-config-prettier prettier vite @vitejs/plugin-react vitest \
  @testing-library/react @testing-library/user-event @testing-library/jest-dom \
  jsdom @playwright/test
```

## 7. shadcn/ui setup (optional, after installing Tailwind)

```bash
npx shadcn@latest init
npx shadcn@latest add button input card dialog tooltip toast
```

This copies the components into `src/components/ui/` — you own them.

## 8. Environment variables

Create `frontend/.env.example`:

```
VITE_API_BASE_URL=/api/v1
VITE_APP_NAME=PartyPlay
VITE_SENTRY_DSN=
```

In dev, Vite proxies `/api` → `http://localhost:8000` (see `vite.config.ts`).

## 9. OpenAPI type generation (optional, later)

The backend publishes `docs/openapi.json`. To generate TypeScript types:

```bash
npm install -D openapi-typescript
npx openapi-typescript ../docs/openapi.json -o src/api/types.generated.ts
```

This gives you a fully typed client matching the backend contract. Run it in CI when the backend
contract changes.
