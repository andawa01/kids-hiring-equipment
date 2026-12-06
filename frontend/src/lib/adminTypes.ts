// Types mirroring the backend admin API (backend/app/schemas/*.py).
// Money arrives as JSON numbers with 2 decimals; dates are YYYY-MM-DD.

export type BookingStatus =
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'cancelled'
  | 'expired'
  | 'completed'
export type Fulfilment = 'pickup' | 'delivery'
export type ItemType = 'equipment' | 'package'
export type PaymentMethod = 'mpesa' | 'cash' | 'bank' | 'other'
export type PaymentStatus = 'pending' | 'confirmed' | 'failed' | 'voided'
export type AgeCategory = 'kids' | 'teenagers' | 'youths' | 'adults' | 'elderly'
export type DiscountType = 'percent' | 'fixed'
export type OfferScope = 'all' | 'equipment' | 'package'
export type TransportKind = 'driver' | 'boda'
export type AdminRole = 'owner' | 'staff'

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface AdminUser {
  id: number
  email: string
  full_name: string
  role: AdminRole
  is_active: boolean
  totp_enabled: boolean
  last_login_at: string | null
}

export interface TokenOut {
  access_token: string
  token_type: string
  expires_at: string
  csrf_token: string
}

export interface Customer {
  id: number
  full_name: string
  phone: string
  email: string | null
}

export interface BookingItemOut {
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
  contents: unknown[]
}

export interface PaymentOut {
  id: number
  amount: number
  currency: string
  method: PaymentMethod
  status: PaymentStatus
  provider: string
  reference: string | null
  phone: string | null
  note: string | null
  failure_reason: string | null
  refunded_amount: number
  refundable_amount: number
  refunded_at: string | null
  recorded_by: string
  received_at: string | null
  created_at: string
}

export interface HistoryOut {
  from_status: string | null
  to_status: string
  changed_by: string
  note: string | null
  created_at: string
}

export interface BookingAdminOut {
  id: number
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
  customer: Customer
  contact_name: string
  contact_email: string | null
  notes: string | null
  admin_note: string | null
  payments: PaymentOut[]
  history: HistoryOut[]
}

export interface BookingListItem {
  id: number
  reference: string
  status: BookingStatus
  start_date: string
  end_date: string
  customer: Customer
  contact_name: string
  currency: string
  total_amount: number
  amount_paid: number
  balance: number
  payment_status: string
  hold_expires_at: string | null
  created_at: string
}

export interface DashboardOut {
  pending_requests: number
  upcoming_bookings: number
  equipment_out_today: { equipment_id: number; name: string; units: number }[]
  revenue_this_month: number
  outstanding_balance: number
}

export interface EquipmentOut {
  id: number
  name: string
  description: string
  category: string
  image_url: string | null
  gallery: string[]
  price_per_day: number
  is_active: boolean
  sort_order: number
  total_units: number
  created_at: string | null
}

export interface PackageItemIn {
  equipment_id: number
  quantity: number
}

export interface PackageItemOut {
  equipment_id: number
  equipment_name: string
  quantity: number
}

export interface PackageOut {
  id: number
  name: string
  description: string
  age_category: AgeCategory
  price: number
  image_url: string | null
  is_active: boolean
  sort_order: number
  items: PackageItemOut[]
  is_bookable: boolean
}

export interface OfferOut {
  id: number
  title: string
  code: string | null
  description: string
  discount_type: DiscountType
  discount_value: number
  max_discount: number | null
  min_subtotal: number | null
  applies_to: OfferScope
  equipment_id: number | null
  package_id: number | null
  starts_on: string | null
  ends_on: string | null
  is_active: boolean
}

export interface TransportOut {
  id: number
  name: string
  kind: TransportKind
  phone: string
  areas_served: string
  is_active: boolean
  sort_order: number
  tel_link: string
}

export interface BlackoutOut {
  id: number
  start_date: string
  end_date: string
}

export type SettingsMap = Record<string, string>

export interface IntegrityOut {
  ok: boolean
  overbookings: unknown[]
}

export interface AuditOut {
  id: number
  created_at: string
  actor: string
  action: string
  entity: string
  entity_id: string | null
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  ip: string | null
  request_id: string | null
}

export interface PaymentStartedOut {
  payment_id: number
  status: PaymentStatus
  message: string
}
