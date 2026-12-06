import React, { useEffect, useMemo, useState } from 'react'
import { useSearchParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/api/client'
import { useCreateBooking } from '@/lib/mutations'
import { useBookingDraft } from '@/stores/booking'
import { useEquipmentDetail, usePackageDetail } from '@/lib/queries'
import { useEquipment, usePackages } from '@/lib/queries'
import { formatMoney } from '@/lib/money'
import { formatISODate, inclusiveDays } from '@/lib/dates'
import { isApiError, userMessage } from '@/lib/errors'
import type {
  BookingCreate,
  BookingItemIn,
  BookingPublicOut,
  QuoteOut,
} from '@/lib/bookingTypes'

const PHONE_RE = /^(?:\+?254|0)?7\d{8}$|^(?:\+?254|0)?1\d{8}$/

function todayISO(): string {
  return formatISODate(new Date())
}

function addDaysISO(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return formatISODate(d)
}

/** Shows the name of a selected item, fetching it from the catalogue. */
function ItemName({ item }: { item: BookingItemIn }) {
  const isEquipment = item.equipment_id != null
  const { data: eq } = useEquipmentDetail(isEquipment ? (item.equipment_id as number) : -1)
  const { data: pkg } = usePackageDetail(!isEquipment ? (item.package_id as number) : -1)
  const name = isEquipment ? eq?.name : pkg?.name
  return (
    <span className="font-medium text-gray-900">
      {name ?? (isEquipment ? `Equipment #${item.equipment_id}` : `Package #${item.package_id}`)}
      {!isEquipment && <span className="ml-2 text-xs text-purple-600">package</span>}
    </span>
  )
}

/** A live countdown to a booking hold's expiry. */
function HoldCountdown({ expiresAt }: { expiresAt: string | null }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000)
    return () => clearInterval(t)
  }, [])
  if (!expiresAt) return null
  const ms = new Date(expiresAt).getTime() - now
  if (ms <= 0) return <span className="font-semibold text-red-600">Hold expired — call us to confirm.</span>
  const mins = Math.floor(ms / 60_000)
  const hrs = Math.floor(mins / 60)
  const label = hrs > 0 ? `${hrs}h ${mins % 60}m` : `${mins}m`
  return <span className="font-semibold text-amber-700">{label} left</span>
}

interface FormErrors {
  [key: string]: string | undefined
}

export default function BookingForm() {
  const [searchParams] = useSearchParams()
  const draft = useBookingDraft()
  const createBooking = useCreateBooking()
  const [confirmed, setConfirmed] = useState<BookingPublicOut | null>(null)
  const [replayed, setReplayed] = useState(false)
  const [errors, setErrors] = useState<FormErrors>({})
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [shortages, setShortages] = useState<
    { equipment_id: number; date: string; available: number; requested: number }[] | null
  >(null)

  // Local form state seeded from the persisted draft.
  const [items, setItems] = useState<BookingItemIn[]>(() => draft.items ?? [])
  const [startDate, setStartDate] = useState<string>(draft.start_date || todayISO())
  const [endDate, setEndDate] = useState<string>(draft.end_date || addDaysISO(2))
  const [fullName, setFullName] = useState<string>(draft.full_name || '')
  const [phone, setPhone] = useState<string>(draft.phone || '')
  const [email, setEmail] = useState<string>(draft.email || '')
  const [fulfilment, setFulfilment] = useState<'pickup' | 'delivery'>(draft.fulfilment || 'pickup')
  const [deliveryAddress, setDeliveryAddress] = useState<string>(draft.delivery_address || '')
  const [notes, setNotes] = useState<string>(draft.notes || '')
  const [promoCode, setPromoCode] = useState<string>(draft.promo_code || '')

  // Seed items from the query string once, if the basket is empty.
  useEffect(() => {
    const eqId = searchParams.get('equipment_id')
    const pkgId = searchParams.get('package_id')
    if (items.length > 0) return
    if (eqId) {
      setItems([{ equipment_id: Number(eqId), package_id: null, quantity: 1 }])
    } else if (pkgId) {
      setItems([{ equipment_id: null, package_id: Number(pkgId), quantity: 1 }])
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Catalogue for the "add item" picker.
  const { data: equipmentData } = useEquipment({ limit: 100 })
  const { data: packageData } = usePackages({ limit: 100 })

  // Live price preview — POST /bookings/quote, enabled only for a valid basket.
  const quoteEnabled =
    items.length > 0 && !!startDate && !!endDate && endDate >= startDate
  const {
    data: quote,
    isFetching: quoteLoading,
    error: quoteError,
  } = useQuery({
    queryKey: ['quote', items, startDate, endDate, promoCode],
    queryFn: async () => {
      const resp = await api.post<QuoteOut>('/bookings/quote', {
        items,
        start_date: startDate,
        end_date: endDate,
        promo_code: promoCode || null,
      })
      return resp.data
    },
    enabled: quoteEnabled,
    retry: false,
  })

  const rentalDays = useMemo(
    () => (startDate && endDate && endDate >= startDate ? inclusiveDays(startDate, endDate) : 0),
    [startDate, endDate]
  )

  function addItem(value: string) {
    const [kind, rawId] = value.split(':')
    const id = Number(rawId)
    if (!id) return
    setItems((prev) => {
      if (prev.some((i) => (kind === 'e' ? i.equipment_id === id : i.package_id === id))) return prev
      return [
        ...prev,
        kind === 'e'
          ? { equipment_id: id, package_id: null, quantity: 1 }
          : { equipment_id: null, package_id: id, quantity: 1 },
      ]
    })
  }

  function changeQty(idx: number, delta: number) {
    setItems((prev) =>
      prev.map((it, i) =>
        i === idx ? { ...it, quantity: Math.min(50, Math.max(1, it.quantity + delta)) } : it
      )
    )
  }

  function removeItem(idx: number) {
    setItems((prev) => prev.filter((_, i) => i !== idx))
  }

  function validate(): boolean {
    const e: FormErrors = {}
    if (items.length === 0) e.items = 'Add at least one item to book.'
    if (!startDate) e.startDate = 'Choose a start date.'
    if (!endDate) e.endDate = 'Choose an end date.'
    if (startDate && endDate && endDate < startDate) e.endDate = 'The end date cannot be before the start date.'
    if (startDate && startDate < todayISO()) e.startDate = 'Pick today or a future date.'
    if (fullName.trim().length < 2) e.fullName = 'Enter your full name.'
    if (!PHONE_RE.test(phone.replace(/\s+/g, ''))) e.phone = 'Enter a valid Kenyan phone number (e.g. 0712 345 678).'
    if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) e.email = 'Enter a valid email or leave it blank.'
    if (fulfilment === 'delivery' && deliveryAddress.trim().length < 5)
      e.deliveryAddress = 'Enter the delivery address.'
    setErrors(e)
    return Object.keys(e).length === 0
  }

  async function handleSubmit(ev: React.FormEvent) {
    ev.preventDefault()
    setSubmitError(null)
    setShortages(null)
    if (!validate()) return

    // Persist the draft and lock in an idempotency key for this attempt.
    draft.setDraft({
      items,
      start_date: startDate,
      end_date: endDate,
      full_name: fullName,
      phone,
      email: email || null,
      fulfilment,
      delivery_address: fulfilment === 'delivery' ? deliveryAddress : null,
      notes: notes || null,
      promo_code: promoCode || null,
    })
    draft.generateKey()
    // Read the key from the store after generating it.
    const key = useBookingDraft.getState().idempotency_key
    if (!key) {
      setSubmitError('Could not prepare the request. Please refresh and try again.')
      return
    }

    const payload: BookingCreate = {
      items,
      start_date: startDate,
      end_date: endDate,
      promo_code: promoCode || null,
      customer: { full_name: fullName.trim(), phone: phone.replace(/\s+/g, ''), email: email || null },
      fulfilment,
      delivery_address: fulfilment === 'delivery' ? deliveryAddress : null,
      notes: notes || null,
    }

    try {
      const result = await createBooking.mutateAsync({ payload, idempotencyKey: key })
      setConfirmed(result.booking)
      setReplayed(result.replayed)
      draft.clearDraft()
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (err) {
      if (isApiError(err)) {
        setShortages(err.shortages ?? null)
      }
      setSubmitError(userMessage(err))
    }
  }

  // ---------------------------------------------------------------- confirmation
  if (confirmed) {
    return (
      <div className="container mx-auto max-w-2xl px-4 py-10">
        <div className="rounded-2xl border border-green-200 bg-green-50 p-8 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-green-600 text-2xl text-white">
            ✓
          </div>
          <h1 className="text-2xl font-bold text-gray-900">
            {replayed ? 'Booking already received' : 'Booking request received!'}
          </h1>
          <p className="mt-2 text-gray-600">
            Your reference is{' '}
            <span className="rounded bg-white px-2 py-1 font-mono text-lg font-bold text-green-700">
              {confirmed.reference}
            </span>
          </p>
          {confirmed.status === 'pending' && (
            <p className="mt-2 text-sm text-gray-600">
              Items are held for you: <HoldCountdown expiresAt={confirmed.hold_expires_at} />
            </p>
          )}
        </div>

        <BookingSummary booking={confirmed} />

        <div className="mt-6 flex flex-col gap-3 sm:flex-row">
          <Link
            to={`/lookup?reference=${encodeURIComponent(confirmed.reference)}&phone=${encodeURIComponent(
              phone.replace(/\s+/g, '')
            )}`}
            className="flex-1 rounded-lg border border-gray-300 px-4 py-3 text-center font-medium text-gray-700 hover:bg-gray-50"
          >
            Manage this booking
          </Link>
          <Link
            to="/equipment"
            className="flex-1 rounded-lg bg-indigo-600 px-4 py-3 text-center font-medium text-white hover:bg-indigo-700"
          >
            Browse more equipment
          </Link>
        </div>
      </div>
    )
  }

  // ---------------------------------------------------------------- form
  return (
    <div className="container mx-auto max-w-5xl px-4 py-8">
      <h1 className="text-3xl font-bold text-gray-900">Request a booking</h1>
      <p className="mt-1 text-gray-600">
        Reservations are free to request. We hold your items while you wait for confirmation.
      </p>

      <form onSubmit={handleSubmit} className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left: form */}
        <div className="space-y-6 lg:col-span-2">
          {/* Items */}
          <section className="rounded-xl border border-gray-200 p-5">
            <h2 className="text-lg font-semibold text-gray-900">1. Items</h2>
            {errors.items && <p className="mt-1 text-sm text-red-600">{errors.items}</p>}
            <ul className="mt-3 space-y-2">
              {items.map((it, idx) => (
                <li
                  key={`${it.equipment_id ?? 'p'}-${it.package_id ?? 'e'}-${idx}`}
                  className="flex items-center justify-between rounded-lg bg-gray-50 px-3 py-2"
                >
                  <ItemName item={it} />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => changeQty(idx, -1)}
                      className="h-7 w-7 rounded-full border border-gray-300 text-gray-600 hover:bg-gray-100"
                    >
                      −
                    </button>
                    <span className="w-6 text-center text-sm font-medium">{it.quantity}</span>
                    <button
                      type="button"
                      onClick={() => changeQty(idx, 1)}
                      className="h-7 w-7 rounded-full border border-gray-300 text-gray-600 hover:bg-gray-100"
                    >
                      +
                    </button>
                    <button
                      type="button"
                      onClick={() => removeItem(idx)}
                      className="ml-2 text-sm text-red-500 hover:underline"
                    >
                      Remove
                    </button>
                  </div>
                </li>
              ))}
              {items.length === 0 && (
                <li className="rounded-lg border border-dashed border-gray-300 px-3 py-4 text-center text-sm text-gray-500">
                  No items yet — add one below or pick from the catalogue.
                </li>
              )}
            </ul>
            <div className="mt-3">
              <select
                defaultValue=""
                onChange={(e) => {
                  addItem(e.target.value)
                  e.currentTarget.value = ''
                }}
                className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm"
              >
                <option value="">+ Add equipment or a package…</option>
                {equipmentData?.items?.map((eq: any) => (
                  <option key={`e-${eq.id}`} value={`e:${eq.id}`}>
                    {eq.name} — {formatMoney(eq.price_per_day)}/day
                  </option>
                ))}
                {packageData?.items?.map((p: any) => (
                  <option key={`p-${p.id}`} value={`p:${p.id}`}>
                    {p.name} (package)
                  </option>
                ))}
              </select>
            </div>
          </section>

          {/* Dates */}
          <section className="rounded-xl border border-gray-200 p-5">
            <h2 className="text-lg font-semibold text-gray-900">2. Dates</h2>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="text-sm text-gray-600">Start date</span>
                <input
                  type="date"
                  value={startDate}
                  min={todayISO()}
                  onChange={(e) => setStartDate(e.target.value)}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
                />
                {errors.startDate && <span className="text-sm text-red-600">{errors.startDate}</span>}
              </label>
              <label className="block">
                <span className="text-sm text-gray-600">End date (inclusive)</span>
                <input
                  type="date"
                  value={endDate}
                  min={startDate || todayISO()}
                  onChange={(e) => setEndDate(e.target.value)}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
                />
                {errors.endDate && <span className="text-sm text-red-600">{errors.endDate}</span>}
              </label>
            </div>
            {rentalDays > 0 && (
              <p className="mt-2 text-sm text-gray-500">
                {rentalDays} rental {rentalDays === 1 ? 'day' : 'days'} (both dates included)
              </p>
            )}
          </section>

          {/* Customer */}
          <section className="rounded-xl border border-gray-200 p-5">
            <h2 className="text-lg font-semibold text-gray-900">3. Your details</h2>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block sm:col-span-2">
                <span className="text-sm text-gray-600">Full name</span>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
                  placeholder="Jane Mwangi"
                />
                {errors.fullName && <span className="text-sm text-red-600">{errors.fullName}</span>}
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
                {errors.phone && <span className="text-sm text-red-600">{errors.phone}</span>}
              </label>
              <label className="block">
                <span className="text-sm text-gray-600">Email (optional)</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
                  placeholder="jane@example.com"
                />
                {errors.email && <span className="text-sm text-red-600">{errors.email}</span>}
              </label>
            </div>

            <fieldset className="mt-4">
              <legend className="text-sm text-gray-600">Fulfilment</legend>
              <div className="mt-1 flex gap-4">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="fulfilment"
                    checked={fulfilment === 'pickup'}
                    onChange={() => setFulfilment('pickup')}
                  />
                  Pick up
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="fulfilment"
                    checked={fulfilment === 'delivery'}
                    onChange={() => setFulfilment('delivery')}
                  />
                  Delivery
                </label>
              </div>
            </fieldset>

            {fulfilment === 'delivery' && (
              <label className="mt-3 block">
                <span className="text-sm text-gray-600">Delivery address</span>
                <textarea
                  value={deliveryAddress}
                  onChange={(e) => setDeliveryAddress(e.target.value)}
                  rows={2}
                  className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
                  placeholder="Estate, street, house number, landmark"
                />
                {errors.deliveryAddress && (
                  <span className="text-sm text-red-600">{errors.deliveryAddress}</span>
                )}
              </label>
            )}

            <label className="mt-3 block">
              <span className="text-sm text-gray-600">Notes (optional)</span>
              <textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                rows={2}
                className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2"
                placeholder="Anything we should know?"
              />
            </label>
          </section>
        </div>

        {/* Right: price summary */}
        <aside className="lg:col-span-1">
          <div className="sticky top-20 rounded-xl border border-gray-200 p-5">
            <h2 className="text-lg font-semibold text-gray-900">Price preview</h2>

            <label className="mt-3 block">
              <span className="text-sm text-gray-600">Promo code (optional)</span>
              <input
                type="text"
                value={promoCode}
                onChange={(e) => setPromoCode(e.target.value.toUpperCase())}
                className="mt-1 w-full rounded-md border border-gray-300 px-3 py-2 uppercase"
                placeholder="PARTY20"
              />
            </label>

            {quoteError && (
              <p className="mt-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
                {userMessage(quoteError)}
              </p>
            )}

            {quoteLoading && <p className="mt-3 text-sm text-gray-500">Updating price…</p>}

            {quote && (
              <div className="mt-3 space-y-3 text-sm">
                <ul className="space-y-1">
                  {quote.lines.map((line, i) => (
                    <li key={i} className="flex justify-between gap-2 text-gray-600">
                      <span className="truncate">
                        {line.name} × {line.quantity}
                      </span>
                      <span className="whitespace-nowrap">{formatMoney(line.line_total, quote.currency)}</span>
                    </li>
                  ))}
                </ul>
                <div className="border-t border-gray-100 pt-2">
                  <Row label="Subtotal" value={formatMoney(quote.subtotal, quote.currency)} />
                  {quote.discount_total > 0 && (
                    <Row
                      label={quote.booking_offer_title || quote.promo_code || 'Discount'}
                      value={`− ${formatMoney(quote.discount_total, quote.currency)}`}
                      accent
                    />
                  )}
                  <Row label={`Tax (${quote.tax_percent}%)`} value={formatMoney(quote.tax, quote.currency)} />
                  <div className="mt-2 flex justify-between border-t border-gray-200 pt-2 text-base font-bold text-gray-900">
                    <span>Total</span>
                    <span>{formatMoney(quote.total, quote.currency)}</span>
                  </div>
                </div>
              </div>
            )}

            {!quoteEnabled && (
              <p className="mt-3 text-sm text-gray-500">Add items and dates to see the price.</p>
            )}

            {submitError && (
              <div className="mt-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
                {submitError}
                {shortages && (
                  <ul className="mt-2 list-disc pl-5">
                    {shortages.map((s, i) => (
                      <li key={i}>
                        Equipment #{s.equipment_id} on {s.date}: {s.available} available, {s.requested}{' '}
                        requested
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <button
              type="submit"
              disabled={createBooking.isPending}
              className="mt-5 w-full rounded-lg bg-indigo-600 px-4 py-3 font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {createBooking.isPending ? 'Sending request…' : 'Request booking'}
            </button>
            <p className="mt-2 text-center text-xs text-gray-400">
              Payment is on delivery — nothing is charged online.
            </p>
          </div>
        </aside>
      </form>
    </div>
  )
}

function Row({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className={`flex justify-between ${accent ? 'text-green-700' : 'text-gray-600'}`}>
      <span className="truncate">{label}</span>
      <span className="whitespace-nowrap">{value}</span>
    </div>
  )
}

/** Read-only booking summary, reused on the confirmation screen. */
export function BookingSummary({ booking }: { booking: BookingPublicOut }) {
  return (
    <div className="mt-6 rounded-xl border border-gray-200 p-5">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-gray-900">Booking summary</h2>
        <StatusPill status={booking.status} />
      </div>
      <dl className="mt-3 grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
        <Detail label="Dates" value={`${booking.start_date} → ${booking.end_date} (${booking.rental_days}d)`} />
        <Detail label="Fulfilment" value={booking.fulfilment} />
        <Detail label="Payment status" value={booking.payment_status} />
        <Detail label="Total" value={formatMoney(booking.total_amount, booking.currency)} />
        <Detail label="Paid" value={formatMoney(booking.amount_paid, booking.currency)} />
        <Detail label="Balance" value={formatMoney(booking.balance, booking.currency)} />
      </dl>
      <ul className="mt-3 space-y-1 border-t border-gray-100 pt-3 text-sm text-gray-600">
        {booking.items.map((it, i) => (
          <li key={i} className="flex justify-between">
            <span>
              {it.name} × {it.quantity}
            </span>
            <span>{formatMoney(it.line_total, booking.currency)}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-2 sm:block">
      <dt className="text-gray-500">{label}</dt>
      <dd className="font-medium text-gray-900">{value}</dd>
    </div>
  )
}

export function StatusPill({ status }: { status: string }) {
  const styles: Record<string, string> = {
    pending: 'bg-amber-100 text-amber-800',
    approved: 'bg-green-100 text-green-800',
    rejected: 'bg-red-100 text-red-800',
    cancelled: 'bg-gray-200 text-gray-700',
    expired: 'bg-gray-200 text-gray-700',
    completed: 'bg-blue-100 text-blue-800',
  }
  return (
    <span className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${styles[status] || 'bg-gray-100 text-gray-700'}`}>
      {status}
    </span>
  )
}
