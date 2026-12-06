// Draft booking store — Zustand-persisted across refreshes.
// Holds the current booking basket { items, dates, customer } before submission.
// See BUILD_PLAN.md §0.7 for the full design.

export interface BookingDraft {
  /** List of { equipment_id | package_id, quantity } */
  items: Array<{ equipment_id: number | null; package_id: number | null; quantity: number }>
  /** Start date (ISO YYYY-MM-DD) */
  start_date: string
  /** End date (ISO YYYY-MM-DD, inclusive) */
  end_date: string
  /** Customer full name */
  full_name: string
  /** Customer phone (Kenyan format, E.164) */
  phone: string
  /** Customer email */
  email: string | null
  /** Fulfilment: 'pickup' | 'delivery' */
  fulfilment: 'pickup' | 'delivery'
  /** Delivery address (required if fulfilment === 'delivery') */
  delivery_address: string | null
  /** Optional notes */
  notes: string | null
  /** Idempotency-Key for the booking creation */
  idempotency_key: string | null
  /** Set the full draft from form values */
  setDraft: (draft: Partial<BookingDraft>) => void
  /** Clear the draft */
  clearDraft: () => void
  /** Generate a new Idempotency-Key */
  generateKey: () => void
}
