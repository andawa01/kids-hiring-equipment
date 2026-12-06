// PartyPlay: Idempotency-Key generation.
// Send as `Idempotency-Key` header on POST /bookings.
// A retry with the same key returns the original booking (200 + Idempotent-Replay: true).
// Keep the generated key in the Zustand store (`stores/booking.ts`) and clear it after success or explicit cancel.

export function generateIdempotencyKey(): string {
  return crypto.randomUUID()
}

export function isValidIdempotencyKey(key: string): boolean {
  return typeof key === 'string' && key.length >= 8 && key.length <= 200
}

export function normalizeIdempotencyKey(key: string): string {
  return key.trim()
}
