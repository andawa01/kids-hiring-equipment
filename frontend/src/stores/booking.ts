// Draft booking store — Zustand, persisted to localStorage.
// Holds the current booking basket { items, dates, customer } before submission
// and the Idempotency-Key so a refresh + retry can never create a second booking.
// See BUILD_PLAN.md §0.7 and §2.3.

import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { generateIdempotencyKey } from '@/lib/idempotency'
import type { BookingItemIn } from '@/lib/bookingTypes'

export interface BookingDraft {
  /** List of { equipment_id | package_id, quantity } */
  items: BookingItemIn[]
  /** Start date (ISO YYYY-MM-DD) */
  start_date: string
  /** End date (ISO YYYY-MM-DD, inclusive) */
  end_date: string
  /** Customer full name */
  full_name: string
  /** Customer phone (Kenyan format) */
  phone: string
  /** Customer email */
  email: string | null
  /** Fulfilment: 'pickup' | 'delivery' */
  fulfilment: 'pickup' | 'delivery'
  /** Delivery address (required if fulfilment === 'delivery') */
  delivery_address: string | null
  /** Optional notes */
  notes: string | null
  /** Optional promo code */
  promo_code: string | null
  /** Idempotency-Key for the booking creation */
  idempotency_key: string | null
  /** Set the full draft from form values */
  setDraft: (draft: Partial<Omit<BookingDraft, 'setDraft' | 'clearDraft' | 'generateKey'>>) => void
  /** Clear the draft and drop the idempotency key */
  clearDraft: () => void
  /** Generate (or reuse) a new Idempotency-Key */
  generateKey: () => void
}

const emptyDraft = {
  items: [] as BookingItemIn[],
  start_date: '',
  end_date: '',
  full_name: '',
  phone: '',
  email: null,
  fulfilment: 'pickup' as const,
  delivery_address: null,
  notes: null,
  promo_code: null,
  idempotency_key: null,
}

export const useBookingDraft = create<BookingDraft>()(
  persist(
    (set, get) => ({
      ...emptyDraft,
      setDraft: (draft) => set(draft),
      clearDraft: () => set({ ...emptyDraft }),
      generateKey: () => {
        // Reuse the existing key if one is already held: a retry after a
        // network hiccup must replay, not create a second booking.
        if (!get().idempotency_key) {
          set({ idempotency_key: generateIdempotencyKey() })
        }
      },
    }),
    { name: 'pp_booking_draft' }
  )
)
