# Configuration reference

Set as environment variables or in `backend/.env`. `ENVIRONMENT=prod` makes the API **refuse to start** when a safety setting is wrong.

| Variable | Default | Notes |
|---|---|---|
| `ENVIRONMENT` | `dev` | `dev`, `test`, `prod` |
| `DATABASE_URL` | local PostgreSQL | `postgresql+psycopg://user:pass@host:5432/db` |
| `TEST_DATABASE_URL` | none | used by `pytest`; **tests empty its tables**, never use a real database |
| `SECRET_KEY` | dev value | **required in prod**, 32+ random characters |
| `ACCESS_TOKEN_MINUTES` | 480 | login lifetime |
| `CORS_ORIGINS` | `http://localhost:5173` | comma-separated website addresses; also the allowed Origins for cookie writes |
| `FRONTEND_URL` | localhost | used in password-reset emails |
| `COOKIE_SAMESITE` / `COOKIE_SECURE` | `lax` / true in prod | cross-site cookies need `none` + secure |
| `TRUST_PROXY_HEADERS` | false | **true behind Render/Railway/nginx** (real client IP, https detection) |
| `ENFORCE_HTTPS` | true in prod | redirect plain http (health checks excepted) |
| `DOCS_ENABLED` | false in prod | `/docs`, `/redoc`, `/openapi.json` |
| `MAX_BODY_BYTES` | 1000000 | request size limit |
| `LOGIN_MAX_FAILURES_EMAIL` / `_IP` / `LOGIN_WINDOW_SECONDS` | 5 / 20 / 900 | login throttle |
| `RATE_LIMIT_BOOKINGS_PER_HOUR` / `RATE_LIMIT_BOOKINGS_PER_PHONE_PER_HOUR` | 30 / 10 | booking requests per IP and per normalised phone, 0 = off |
| `RATE_LIMIT_LOOKUP_FAILURES` | 10 | wrong reference/phone guesses per IP **and** per phone per 15 min, 0 = off |
| `DEFAULT_HOLD_MINUTES` | 120 | how long a pending request holds stock (owner can change in Settings) |
| `MAX_RENTAL_DAYS` | 14 | longest booking |
| `MIN_LEAD_HOURS` / `MAX_ADVANCE_DAYS` | 0 / 365 | notice and horizon (Settings can override) |
| `AVAILABILITY_MAX_DAYS` | 366 | longest date range a calendar request may ask for (inclusive) |
| `CANCEL_CUTOFF_HOURS` | 24 | customers can't cancel/move an approved booking later than this before it starts |
| `TAX_PERCENT` / `CURRENCY` | 0 / KES | tax added to totals |
| `CUSTOMER_RETENTION_DAYS` | 730 | personal data of old, settled customers is anonymised |
| `TIMEZONE` | `Africa/Nairobi` | used for every "today" decision |
| `RUN_SCHEDULER` | true | false when the `scheduler` container runs |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_TIMEOUT` | 10 / 10 / 30 | per worker process |
| `STATEMENT_TIMEOUT_MS` / `SLOW_QUERY_MS` | 15000 / 500 | PostgreSQL cancels runaway queries; slow ones are logged |
| `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD` | defaults | used by `python -m app.seed`; prod refuses the default password |
| `SMTP_*`, `OWNER_EMAIL` | empty | no `SMTP_HOST` = emails are only logged |
| `CLOUDINARY_*` | empty | needed for `POST /admin/uploads/sign` |
| `MPESA_ENV`, `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_CALLBACK_BASE_URL`, `MPESA_CALLBACK_SECRET` | empty | all six needed to enable STK push; start with `sandbox` |
| `LOG_LEVEL`, `LOG_JSON`, `SENTRY_DSN` | INFO, true, empty | JSON logs for log tools; Sentry optional |

Owner-editable in the app (`PATCH /admin/settings`): contact details and social links, `hold_minutes`, `min_lead_hours`, `max_advance_days`, `cancel_cutoff_hours`, `tax_percent`, `deposit_percent`, `owner_notification_email`, `payment_provider` (`pay_on_delivery` by default, or `mpesa` once configured).
