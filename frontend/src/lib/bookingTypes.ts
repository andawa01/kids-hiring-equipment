// PartyPlay booking types — mirror the backend schemas in
// backend/app/schemas/booking.py. Money is always a JSON number (2 dp),
// dates are ISO YYYY-MM-DD and rental days are inclusive.

export type ItemType = 'equipment' | 'package'
export type BookingStatus = 'pending' | 'approved' | 'rejected' | 'cancelled' | 'expired' | 'completed'
export type Fulfilment = 'pickup' | 'delivery'
export type PaymentMethod = 'mpesa' | 'cash' | 'bank' | 'other'

/** One item the customer wants to book. Exactly one id must be set. */
export interface BookingItemIn {
  equipment_id: number | null
  package_id: number | null
  quantity: number
}

/** Body for POST /bookings/quote (and the item part of POST /bookings). */
export interface QuoteRequest {
  items: BookingItemIn[]
  start_date: string
  end_date: string
  promo_code?: string | null
}

export interface QuoteLine {
  item_type: ItemType
  equipment_id: number | null
  package_id: number | null
  name: string
  quantity: number
  unit_price: number
  line_subtotal: number
  discount: number
  line_total: number
  offer_title: string | null
}

/** Response from POST /bookings/quote. */
export interface QuoteOut {
  rental_days: number
  currency: string
  lines: QuoteLine[]
  subtotal: number
  line_discounts: number
  booking_discount: number
  booking_offer_title: string | null
  promo_code: string | null
  discount_total: number
  tax_percent: number
  tax: number
  total: number
}

export interface CustomerIn {
  full_name: string
  phone: string
  email?: string | null
}

/** Body for POST /bookings. QuoteRequest plus customer + fulfilment. */
export interface BookingCreate extends QuoteRequest {
  customer: CustomerIn
  fulfilment: Fulfilment
  delivery_address?: string | null
  notes?: string | null
}

export interface BookingItemOut extends QuoteLine {
  contents: unknown[]
}

export interface PaymentOut {
  id: number
  amount: number
  currency: string
  method: PaymentMethod
  status: 'pending' | 'confirmed' | 'failed' | 'voided'
  provider: string
  reference: string | null
  phone: string | null
  note: string | null
  refunded_amount: number
  refundable_amount: number
  recorded_by: string
  received_at: string | null
  created_at: string
}

/** Response from POST /bookings, POST /bookings/lookup, cancel & reschedule. */
export interface BookingPublicOut {
  reference: string
  status: BookingStatus
  start_date: string
  end_date: string
  rental_days: number
  fulfilment: Fulfilment
  delivery_address: string | null
  hold_expires_at: string | null
  items: BookingItemOut[]
  currency: string
  subtotal: number
  discount_total: number
  booking_offer_title: string | null
  promo_code: string | null
  tax_amount: number
  total_amount: number
  amount_paid: number
  balance: number
  refunded_amount: number
  refundable_amount: number
  payment_status: string
  reschedule_count: number
  created_at: string
}

/** Body for POST /bookings/lookup { reference, phone }. */
export interface LookupIn {
  reference: string
  phone: string
}

/** Body for POST /bookings/cancel. */
export interface CancelIn extends LookupIn {
  reason?: string | null
}

/** Body for POST /bookings/reschedule (same number of days). */
export interface RescheduleIn extends LookupIn {
  start_date: string
  end_date: string
}
