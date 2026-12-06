// Booking mutations — wrap the public booking endpoints with TanStack Query.
// Uses the shared `api` axios instance so CSRF + error normalisation (ApiError)
// behave the same way as the rest of the app.
// See docs/API_CONTRACT.md "Customer flow".

import { useMutation } from '@tanstack/react-query'
import { api } from '@/api/client'
import type {
  BookingCreate,
  BookingPublicOut,
  CancelIn,
  LookupIn,
  QuoteOut,
  QuoteRequest,
  RescheduleIn,
} from '@/lib/bookingTypes'

/** POST /bookings/quote — price preview. Nothing is reserved. */
export function useQuote() {
  return useMutation({
    mutationFn: async (payload: QuoteRequest) => {
      const resp = await api.post<QuoteOut>('/bookings/quote', payload)
      return resp.data
    },
  })
}

export interface CreateBookingResult {
  booking: BookingPublicOut
  /** True when the backend replayed a previous request for the same key (200). */
  replayed: boolean
}

/**
 * POST /bookings with an Idempotency-Key header.
 * 201 = created, 200 + `Idempotent-Replay: true` = replayed, 422 = validation,
 * 409 = not_available (with `shortages`).
 */
export function useCreateBooking() {
  return useMutation({
    mutationFn: async ({
      payload,
      idempotencyKey,
    }: {
      payload: BookingCreate
      idempotencyKey: string
    }): Promise<CreateBookingResult> => {
      const resp = await api.post<BookingPublicOut>('/bookings', payload, {
        headers: { 'Idempotency-Key': idempotencyKey },
      })
      const replayed = String(resp.headers['idempotent-replay'] ?? '') === 'true'
      return { booking: resp.data, replayed }
    },
  })
}

/** POST /bookings/lookup { reference, phone }. Reference + phone go in the BODY. */
export function useLookupBooking() {
  return useMutation({
    mutationFn: async (payload: LookupIn) => {
      const resp = await api.post<BookingPublicOut>('/bookings/lookup', payload)
      return resp.data
    },
  })
}

/** POST /bookings/cancel { reference, phone, reason? }. */
export function useCancelBooking() {
  return useMutation({
    mutationFn: async (payload: CancelIn) => {
      const resp = await api.post<BookingPublicOut>('/bookings/cancel', payload)
      return resp.data
    },
  })
}

/** POST /bookings/reschedule { reference, phone, start_date, end_date } — same length only. */
export function useRescheduleBooking() {
  return useMutation({
    mutationFn: async (payload: RescheduleIn) => {
      const resp = await api.post<BookingPublicOut>('/bookings/reschedule', payload)
      return resp.data
    },
  })
}
