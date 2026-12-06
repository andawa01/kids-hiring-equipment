import React, { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useLookupBooking, useCancelBooking, useRescheduleBooking } from '@/lib/mutations'
import { BookingSummary, StatusPill } from '@/routes/book'
import { useBookingDraft } from '@/stores/booking'
import { formatISODate, parseISODate, inclusiveDays } from '@/lib/dates'
import { userMessage } from '@/lib/errors'
import type { BookingPublicOut } from '@/lib/bookingTypes'

function addDays(startISO: string, daysToAdd: number): string {
  const d = parseISODate(startISO)
  d.setDate(d.getDate() + daysToAdd)
  return formatISODate(d)
}

export default function Lookup() {
  const [searchParams] = useSearchParams()
  const lookup = useLookupBooking()
  const cancel = useCancelBooking()
  const reschedule = useRescheduleBooking()
  const lastDraft = useBookingDraft()

  const [reference, setReference] = useState(searchParams.get('reference') || '')
  const [phone, setPhone] = useState(searchParams.get('phone') || lastDraft.phone || '')
  const [booking, setBooking] = useState<BookingPublicOut | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Reschedule state
  const [newStart, setNewStart] = useState('')
  const [showReschedule, setShowReschedule] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  async function handleLookup(ev: React.FormEvent) {
    ev.preventDefault()
    setError(null)
    setBooking(null)
    setShowReschedule(false)
    setActionError(null)
    try {
      const found = await lookup.mutateAsync({
        reference: reference.trim().toUpperCase(),
        phone: phone.replace(/\s+/g, ''),
      })
      setBooking(found)
      setNewStart(found.start_date)
    } catch (err) {
      setError(userMessage(err))
    }
  }

  async function handleCancel() {
    if (!booking) return
    if (!window.confirm('Cancel this booking? This cannot be undone.')) return
    setActionError(null)
    try {
      const updated = await cancel.mutateAsync({
        reference: booking.reference,
        phone: phone.replace(/\s+/g, ''),
        reason: 'Cancelled by customer',
      })
      setBooking(updated)
    } catch (err) {
      setActionError(userMessage(err))
    }
  }

  async function handleReschedule(ev: React.FormEvent) {
    ev.preventDefault()
    if (!booking) return
    setActionError(null)
    const length = inclusiveDays(booking.start_date, booking.end_date)
    const newEnd = addDays(newStart, length - 1)
    try {
      const updated = await reschedule.mutateAsync({
        reference: booking.reference,
        phone: phone.replace(/\s+/g, ''),
        start_date: newStart,
        end_date: newEnd,
      })
      setBooking(updated)
      setShowReschedule(false)
    } catch (err) {
      setActionError(userMessage(err))
    }
  }

  const canModify = booking && (booking.status === 'pending' || booking.status === 'approved')

  return (
    <div className="container mx-auto max-w-2xl px-4 py-10">
      <h1 className="text-3xl font-bold text-gray-900">Manage your booking</h1>
      <p className="mt-1 text-gray-600">Enter the reference we sent you and the phone number on the booking.</p>

      <form onSubmit={handleLookup} className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="text-sm text-gray-600">Reference</span>
          <input
            type="text"
            value={reference}
            onChange={(e) => setReference(e.target.value.toUpperCase())}
            className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 font-mono uppercase"
            placeholder="PP-ABCD2345"
          />
        </label>
        <label className="block">
          <span className="text-sm text-gray-600">Phone</span>
          <input
            type="tel"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
            placeholder="0712 345 678"
          />
        </label>
        <div className="sm:col-span-2">
          <button
            type="submit"
            disabled={lookup.isPending}
            className="rounded-lg bg-indigo-600 px-5 py-3 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {lookup.isPending ? 'Looking…' : 'Find booking'}
          </button>
        </div>
      </form>

      {error && (
        <p className="mt-4 rounded-md bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>
      )}

      {booking && (
        <div className="mt-8">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold text-gray-900">
              {booking.reference}{' '}
              <span className="text-sm font-normal text-gray-500">({booking.status})</span>
            </h2>
            <StatusPill status={booking.status} />
          </div>

          <BookingSummary booking={booking} />

          {actionError && (
            <p className="mt-4 rounded-md bg-red-50 px-4 py-3 text-sm text-red-700">{actionError}</p>
          )}

          {canModify && (
            <div className="mt-6 space-y-4">
              {!showReschedule ? (
                <div className="flex flex-col gap-3 sm:flex-row">
                  <button
                    type="button"
                    onClick={() => setShowReschedule(true)}
                    className="flex-1 rounded-lg border border-gray-300 px-4 py-3 font-medium text-gray-700 hover:bg-gray-50"
                  >
                    Move dates
                  </button>
                  <button
                    type="button"
                    onClick={handleCancel}
                    disabled={cancel.isPending}
                    className="flex-1 rounded-lg border border-red-200 px-4 py-3 font-medium text-red-600 hover:bg-red-50 disabled:opacity-60"
                  >
                    {cancel.isPending ? 'Cancelling…' : 'Cancel booking'}
                  </button>
                </div>
              ) : (
                <form onSubmit={handleReschedule} className="rounded-xl border border-gray-200 p-4">
                  <p className="text-sm text-gray-600">
                    Bookings can be moved to new dates of the same length ({booking.rental_days}{' '}
                    {booking.rental_days === 1 ? 'day' : 'days'}). The price stays the same.
                  </p>
                  <label className="mt-3 block">
                    <span className="text-sm text-gray-600">New start date</span>
                    <input
                      type="date"
                      value={newStart}
                      min={formatISODate(new Date())}
                      onChange={(e) => setNewStart(e.target.value)}
                      className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
                    />
                  </label>
                  {newStart && (
                    <p className="mt-1 text-sm text-gray-500">
                      New dates: {newStart} → {addDays(newStart, booking.rental_days - 1)}
                    </p>
                  )}
                  <div className="mt-3 flex gap-3">
                    <button
                      type="submit"
                      disabled={reschedule.isPending || !newStart}
                      className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-700 disabled:opacity-60"
                    >
                      {reschedule.isPending ? 'Moving…' : 'Confirm new dates'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowReschedule(false)}
                      className="rounded-lg border border-gray-300 px-4 py-2 font-medium text-gray-700 hover:bg-gray-50"
                    >
                      Keep current dates
                    </button>
                  </div>
                </form>
              )}
            </div>
          )}

          {booking.status === 'cancelled' && (
            <p className="mt-4 rounded-md bg-gray-50 px-4 py-3 text-sm text-gray-600">
              This booking has been cancelled.
            </p>
          )}
        </div>
      )}
    </div>
  )
}
