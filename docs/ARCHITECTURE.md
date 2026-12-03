# Architecture

```mermaid
flowchart LR
  W[Website - React] -- HTTPS JSON --> API
  subgraph API[FastAPI app  /api/v1]
    MW[Middleware: request id, security headers, body limit, ETag] --> R[Routers]
    R --> S[Services: bookings, availability, pricing, payments]
    R --> A[Auth: bearer token or cookie + CSRF]
  end
  S --> DB[(PostgreSQL)]
  SCH[Scheduler process] --> S
  S -. email .-> SMTP
  S -. STK push .-> MP[Safaricom Daraja]
  MP -. callback .-> R
  W -. photo upload, signed by API .-> CL[Cloudinary]
```

```
backend/app/
  main.py          app, error handlers, health
  core/            config, database, security, ratelimit, middleware, logging, errors
  api/             routers (thin: validate, call a service, shape the response)
  services/        ALL business rules (availability, pricing, bookings, payments, maintenance)
  models/          SQLAlchemy tables      schemas/   Pydantic request/response models
  tasks/           scheduler (expire holds, complete rentals, housekeeping)
alembic/versions/  0001 initial schema, 0002 production hardening (with data migration)
```

## Booking life cycle
```mermaid
stateDiagram-v2
  [*] --> pending: customer submits (stock held ~2h)
  pending --> approved: owner approves (availability re-checked)
  pending --> rejected: owner rejects
  pending --> expired: hold runs out
  pending --> cancelled: customer or owner
  approved --> cancelled: customer (before cut-off) or owner
  approved --> completed: after the last day (automatic) or owner
```
Rejected, cancelled and expired bookings release their stock at once.

## Creating a booking (what happens inside one database transaction)
```mermaid
sequenceDiagram
  participant C as Customer
  participant A as API
  participant D as PostgreSQL
  C->>A: POST /bookings (Idempotency-Key)
  A->>D: claim the idempotency key (unique)
  A->>D: validate dates, price the basket with offers + tax
  A->>D: SELECT ... FOR UPDATE on the stock rows (sorted by id)
  A->>D: read booking_demand for overlapping days, compare with units owned
  alt enough stock on EVERY day
    A->>D: insert customer (upsert), booking, items, demand rows, history
    A->>D: COMMIT (locks released)
    A-->>C: 201 + reference
  else not enough
    A->>D: ROLLBACK (the key is released too)
    A-->>C: 409 not_available + what is short
  end
```

## Why double booking cannot happen
1. The stock rows are **locked** while a request checks and saves, so two customers queue up and the second one sees the first one's booking.
2. **Approval re-checks** availability inside its own lock.
3. Stock can't be lowered below what is promised.
4. A scheduled **integrity monitor** (and `GET /admin/system/integrity`) re-verifies "units held ≤ units owned on every day" straight from the data.
5. Proven by tests that fire 12 to 20 simultaneous requests, including across 4 server processes.

Dates are **inclusive**: a booking 10-12 Nov holds the 10th, 11th and 12th; one ending the 12th and one starting the 13th are back-to-back.
