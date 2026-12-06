# API contract

Base URL **`/api/v1`**. The older `/api/*` still answers but carries `Deprecation: true` and a `Link` to the new address; it will be removed in a future major version.
Interactive docs at `/docs` (switched off in production, or enable with `DOCS_ENABLED=true`).

## Conventions
| Topic | Rule |
|---|---|
| Errors | always `{"detail": "...", "code": "machine_code", "request_id": "..."}`; validation errors add `"errors":[{"field","message"}]`; stock problems add `"shortages"` |
| Lists | `{"items":[...], "total": N, "limit": L, "offset": O}`; `?limit=` (1-200, default 50) and `?offset=` |
| Money | JSON **numbers** with 2 decimals (`3500.0`), currency in `currency` (KES) |
| Dates | ISO `YYYY-MM-DD`; rental days are **inclusive**; timestamps are UTC ISO-8601 |
| Updates | `PATCH` with only the fields that change (`PUT` is accepted as an alias) |
| Request id | send `X-Request-ID` or one is generated; it is returned in the header and in every error body |
| Caching | public catalogue GETs carry `ETag`/`Cache-Control`; send `If-None-Match` for `304`. Availability, bookings and admin are never cached |
| Rate limits | `429` with `Retry-After` seconds and `code: rate_limited` |

## Authentication (admin)
`POST /auth/login {email, password, otp?}` returns `{access_token, expires_at, csrf_token}` **and** sets an HttpOnly session cookie.
* **Bearer:** `Authorization: Bearer <access_token>`. No CSRF concerns.
* **Cookie:** the browser sends it automatically. For `POST/PATCH/PUT/DELETE` also send `X-CSRF-Token: <csrf_token>` (also in the readable `pp_csrf` cookie) from an allowed origin, or you get `403 csrf_failed`. Use `fetch(..., {credentials: "include"})`.
* `POST /auth/logout` ends the session now; `/auth/logout-all` ends all; changing the password signs out other devices.
* Roles: `owner` (everything, incl. `/admin/admins`) and `staff` (everything else in `/admin`).

## Customer flow
```bash
# 1. price it (nothing is reserved)
curl -X POST $API/bookings/quote -H 'Content-Type: application/json' -d '{
  "items":[{"equipment_id":1,"quantity":2}],"start_date":"2026-12-20","end_date":"2026-12-22",
  "promo_code":"PARTY20"}'   # promo_code is optional

# 2. request it. Send an Idempotency-Key so a retry can never create a second booking
curl -X POST $API/bookings -H 'Content-Type: application/json' -H 'Idempotency-Key: 6f1c2c1e-...' -d '{
  "items":[{"equipment_id":1,"quantity":2}],"start_date":"2026-12-20","end_date":"2026-12-22",
  "customer":{"full_name":"Jane Mwangi","phone":"0712345678","email":"jane@example.com"},
  "fulfilment":"pickup"}'
#   201 first time; 200 + header Idempotent-Replay: true when repeated; 409 not_available if stock is short

# 3. later: look it up / change it. Reference + phone go in the BODY (never the URL)
curl -X POST $API/bookings/lookup     -d '{"reference":"PP-ABCD2345","phone":"0712345678"}' -H 'Content-Type: application/json'
curl -X POST $API/bookings/reschedule -d '{"reference":"...","phone":"...","start_date":"...","end_date":"..."}' -H 'Content-Type: application/json'  # same number of days
curl -X POST $API/bookings/cancel     -d '{"reference":"...","phone":"...","reason":"..."}' -H 'Content-Type: application/json'
curl -X POST $API/bookings/pay/mpesa  -d '{"reference":"...","phone":"..."}' -H 'Content-Type: application/json'                         # needs M-Pesa configured
```

## Pay on delivery (launch option)
`GET /settings` exposes `payment_provider`; the default is `pay_on_delivery`. Nothing is charged online:
the booking stays `unpaid` until the owner or delivery person collects the money on hand-over. Record it
from the admin area (omit `amount` to settle the whole balance; partial amounts are allowed):
```bash
curl -X POST $API/admin/bookings/12/payments/pay-on-delivery \
  -H 'Authorization: Bearer <token>' -H 'Content-Type: application/json' \
  -d '{"amount":1500,"method":"cash","reference":"POD-12"}'
# -> BookingAdminOut with payment_status "partial" or "paid", balance, and a confirmed payment row
```
This endpoint is the **simulated** collection path for the pay-on-delivery provider. It is admin-only, so
it cannot be used by a stranger to mark a booking paid. Send an `Idempotency-Key` to make a retry safe.
The owner can switch `payment_provider` to `mpesa` later from `PATCH /admin/settings` once M-Pesa is configured.

Refunds are recorded against the payment, not the booking. Omit `amount` to refund whatever is left;
partial refunds can be repeated. Booking totals expose `refunded_amount`, `refundable_amount` and the
recomputed `amount_paid`/`balance`:
```bash
curl -X POST $API/admin/bookings/12/payments/3/refund \
  -H 'Authorization: Bearer <token>' -H 'Content-Type: application/json' \
  -d '{"amount":500,"reason":"damaged slide"}'
```
A payment with refunds cannot be voided; record another refund instead. `void` remains for payments
recorded by mistake. Refund errors are `422 over_refund`, `409 already_refunded`, and `409 has_refunds`
when a refunded payment is voided.

## Settings and chat
`GET /settings` is public and returns the business details, social links and `whatsapp_link`. The owner
may save the WhatsApp number locally (`0712 345 678`, `712345678`) or with a country code
(`+254 712 345 678`, `+254 0712 345 678`, `00254 712 345 678`, or another country such as
`+44 20 7946 0958`). Unusable values are rejected with `422 invalid_setting`. The API always returns the
link as `https://wa.me/<international digits>` (for example `https://wa.me/254712345678`), or `""` when no
number is configured.
For a chat button with the item already mentioned, call the item's endpoint — no client-side encoding needed:
```bash
curl "$API/equipment/1/whatsapp-link"
# -> {"equipment_id":1,"name":"Bouncing Castle",
#     "message":"Hi PartyPlay, I would like to ask about Bouncing Castle.",
#     "whatsapp_link":"https://wa.me/254712345678?text=Hi%20PartyPlay%2C%20I%20would%20like..."}
#    whatsapp_link is "" when no number is configured: hide the button
```
For any other page, append `?text=<url-encoded message>` to `whatsapp_link` yourself.

## Offers
Offers are applied automatically by `POST /bookings/quote` and `POST /bookings`: the best matching
line offer (equipment or package) wins, then the best whole-booking offer discounts what is left.
`starts_on`/`ends_on` are inclusive, `min_subtotal` and `max_discount` are honoured, and a fixed
discount never exceeds the amount it discounts. The applied titles, amounts and offer ids are copied
onto the booking and its lines, so editing an offer never changes a booking that already exists.
`GET /admin/offers/stats` reports, per offer, how many live bookings used it and how much it gave
away (cancelled, rejected and expired requests are not counted).

**Promo codes.** An offer may carry a `code` (3–32 characters, `A-Z`, `0-9`, `_`, `-`; stored and
compared upper-case). A coded offer is *not* applied automatically and is not listed by
`GET /offers`; the customer sends `promo_code` on `POST /bookings/quote` or `POST /bookings`. An
entered code is the **only** offer evaluated for that quote — automatic offers are ignored rather
than stacked. The used code is echoed as `promo_code` and saved on the booking. Errors are `422`:
`invalid_promo_code` (unknown or switched off), `promo_not_running` (outside its dates),
`promo_not_applicable` (targets items that are not in the booking) and `promo_minimum_not_met`
(the booking does not reach the offer's `min_subtotal`).

## Availability & calendar
Dates are **inclusive**, and every calendar request is capped at `AVAILABILITY_MAX_DAYS` (366 by default; see `CONFIGURATION.md`).
```bash
# one item, day by day (start defaults to today; end defaults to start + 60 days)
curl "$API/equipment/1/availability?start=2026-12-20&end=2027-01-19"
# -> {"equipment_id":1,"days":[{"date":"2026-12-20","total_units":5,"booked_units":2,"available_units":3},...],"min_available":3}

# a whole calendar viewport in ONE request (comma-separated ids; 1-50 items)
curl "$API/equipment/availability?equipment_ids=1,2,3&start=2026-12-20&end=2027-01-19"
# -> {"start_date":"2026-12-20","end_date":"2027-01-19","items":[{"equipment_id":1,"days":[...],"min_available":3},...]}

# a package: complete copies that fit each day = the minimum across its items
curl "$API/packages/4/availability?start=2026-12-20&end=2027-01-19"
# -> {"package_id":4,"days":[{"date":"2026-12-20","available_units":1},...],"min_available":1}
```
A switched-off item is treated as not found by these endpoints, and makes every package that contains it report `0`.

## Frequently met error codes
`not_available` (409, with `shortages`) · `closed_date`, `too_soon`, `too_far_ahead`, `past_date` (422) · `hold_expired` (409) · `cancellation_closed`, `reschedule_closed` (409) · `length_mismatch` (422) · `idempotency_mismatch` (422) · `idempotency_in_progress` (409) · `stock_below_holds` (409) · `duplicate_payment` (409) · `overpayment` (422) · `weak_password` (422) · `invalid_credentials`, `otp_required`, `invalid_otp` (401) · `csrf_failed` (403) · `rate_limited` (429) · `validation_error` (422) · `invalid_promo_code`, `promo_not_running`, `promo_not_applicable`, `promo_minimum_not_met` (422) · `duplicate_promo_code` (409).

## Versioning policy
Backwards-compatible additions (new fields, endpoints, error codes) are made within `/api/v1`. Breaking changes ship as `/api/v2`, with `/api/v1` kept for at least 6 months and marked `Deprecation`. Clients must ignore unknown fields.

## For the frontend developer: what changed from the first version
`/api` → `/api/v1` · lists are now `{items,…}` · `PUT` → `PATCH` · booking lookup is `POST /bookings/lookup` · `Idempotency-Key` header on booking creation · new fields `currency`, `tax_amount`, `payment_status`, `contact_name`, package `is_bookable`.
