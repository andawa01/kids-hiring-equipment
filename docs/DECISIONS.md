# Decisions from the proposal (section 10) and where they stand

| | Decision | Status in this build |
|---|---|---|
| A | WhatsApp chat button at launch | `GET /settings` returns `whatsapp_link`; built-in chat stays a later phase |
| B | Customers request, owner approves | implemented (pending → approved/rejected); the owner can approve a lapsed request on purpose with `override` |
| C | Payments/deposits | **Pay on delivery is the launch option** (`payment_provider`, default `pay_on_delivery`), simulated in this build by the admin-only `POST /admin/bookings/{id}/payments/pay-on-delivery` collection endpoint. No card or phone prompt is needed; the balance is recorded when the items are handed over. Refunds are recorded per payment, fully or partially. M-Pesa STK push remains available as an optional later provider (needs the `MPESA_*` settings; test in the Daraja sandbox first). `deposit_percent` is a stored setting for the website to use |
| D | Transport | arranged separately (contacts with tap-to-call); no delivery fee is added to totals |
| E | Domain/hosting in the owner's name | deployment task (see `docs/DEPLOYMENT.md`) |
| F | Hold time | 2 hours, editable (`hold_minutes`, minimum 5) |

## Assumptions to confirm with the owner
* Equipment prices are per day; a package has one fixed price per booking.
* Offers apply automatically when running today; a booking-wide offer applies after line offers; offers can have a cap and a minimum spend.
* Longest booking is 14 days (`MAX_RENTAL_DAYS`). Dates are inclusive.
* Customers can change an **approved** booking only until 24 hours before it starts (`cancel_cutoff_hours`), and may only move it to dates of the same length.
* Personal details of customers whose last booking ended more than 2 years ago and who owe nothing are anonymised automatically.
* Tax is 0 % unless the owner sets `tax_percent`.
