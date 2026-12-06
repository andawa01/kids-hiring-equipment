# The client's 10 requirements and where they live

| # | Requirement | Where it is in the API |
|---|---|---|
| 1 | Equipment section | `GET /equipment`, `/equipment/{id}`, search/filter/sort, photos via Cloudinary |
| 2 | Packages by age group | `GET /packages?age_category=kids\|teenagers\|youths\|adults\|elderly`, owner CRUD |
| 3 | Editable price on each item | `PATCH /admin/equipment/{id}` (`price_per_day`), audited; existing bookings keep their price |
| 4 | Chat with customers | `GET /settings` returns `whatsapp_link` (`https://wa.me/254…`, built from a number saved locally or internationally) and `GET /equipment/{id}/whatsapp-link` returns it with the item name prefilled; WhatsApp chat button at launch |
| 5 | Order button, no double orders | `POST /bookings`: locked stock check, idempotent, throttled per IP and phone, proven by concurrency tests; customers can cancel or move their own booking by reference + phone |
| 6 | Advance booking with calendar | `GET /equipment/{id}/availability` (day by day), `GET /equipment/availability` (many items in one request), `GET /packages/{id}/availability`, `GET /closed-dates` |
| 7 | Social media links | `GET /settings` (Instagram, Facebook, TikTok, WhatsApp, email), owner-editable |
| 8 | Transport with call button | `GET /transport` with `tel:` links, owner CRUD |
| 9 | Bundles with editable prices | packages (items + own price), validated against stock |
| 10 | Editable offers | `GET /offers` (running today), owner CRUD with dates, caps, minimum spend and optional **promo codes**; applied in quotes and saved on the booking, with `GET /admin/offers/stats` for redemptions |

Beyond the proposal, added during hardening: customer self-service cancel/reschedule, **pay-on-delivery with a simulated admin collection path**, optional M-Pesa prompts, payment records, voiding and full/partial refunds, hold-expiry emails, closed dates, notice/horizon rules, admin team with roles and two-factor, audit log, integrity monitor, data anonymisation.
Still planned for later (as in the proposal): customer accounts, built-in live chat, driver tracking, reports and analytics.
