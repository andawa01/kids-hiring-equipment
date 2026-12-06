import React, { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { toast } from 'sonner'
import {
  useAddPayment,
  useAdminBooking,
  useAdminBookings,
  useDecision,
  useMpesaPrompt,
  usePayOnDelivery,
  useRefundPayment,
  useVoidPayment,
  type DecisionAction,
} from '@/lib/adminApi'
import { formatMoney } from '@/lib/money'
import { isApiError } from '@/lib/errors'
import type { BookingStatus, PaymentMethod, PaymentOut } from '@/lib/adminTypes'
import {
  Button,
  Card,
  Checkbox,
  EmptyState,
  ErrorNote,
  Field,
  Input,
  Loading,
  Modal,
  PageHeader,
  Pagination,
  Pill,
  Select,
  Td,
  Textarea,
  Th,
} from '@/components/admin/ui'

const STATUS_OPTIONS: { value: BookingStatus | ''; label: string }[] = [
  { value: '', label: 'All statuses' },
  { value: 'pending', label: 'Pending' },
  { value: 'approved', label: 'Approved' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'cancelled', label: 'Cancelled' },
  { value: 'expired', label: 'Expired' },
  { value: 'completed', label: 'Completed' },
]

function errText(e: unknown): string {
  return isApiError(e) ? e.detail : 'Something went wrong.'
}

export default function AdminBookings() {
  const [params, setParams] = useSearchParams()
  const openParam = params.get('open')
  const openId = openParam ? Number(openParam) : null

  const [status, setStatus] = useState<BookingStatus | ''>((params.get('status') as BookingStatus) || '')
  const [q, setQ] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [sort, setSort] = useState<'created_desc' | 'created_asc' | 'start_asc' | 'start_desc'>('created_desc')
  const [offset, setOffset] = useState(0)
  const limit = 25

  const query = useAdminBookings({
    ...(status ? { status } : {}),
    ...(q.trim() ? { q: q.trim() } : {}),
    ...(start ? { start } : {}),
    ...(end ? { end } : {}),
    sort,
    limit,
    offset,
  })

  const openBooking = (id: number) => {
    const next = new URLSearchParams(params)
    next.set('open', String(id))
    setParams(next)
  }
  const closeBooking = () => {
    const next = new URLSearchParams(params)
    next.delete('open')
    setParams(next)
  }

  return (
    <div>
      <PageHeader title="Bookings" subtitle="Approve requests, take payments and manage the job list." />

      <Card className="mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <Field label="Status">
            <Select
              value={status}
              onChange={(e) => {
                setStatus(e.target.value as BookingStatus | '')
                setOffset(0)
              }}
            >
              {STATUS_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Search">
            <Input
              placeholder="Reference, name or phone"
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setOffset(0)
              }}
            />
          </Field>
          <Field label="From">
            <Input
              type="date"
              value={start}
              onChange={(e) => {
                setStart(e.target.value)
                setOffset(0)
              }}
            />
          </Field>
          <Field label="To">
            <Input
              type="date"
              value={end}
              onChange={(e) => {
                setEnd(e.target.value)
                setOffset(0)
              }}
            />
          </Field>
          <Field label="Sort">
            <Select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
              <option value="created_desc">Newest first</option>
              <option value="created_asc">Oldest first</option>
              <option value="start_asc">Start date ↑</option>
              <option value="start_desc">Start date ↓</option>
            </Select>
          </Field>
        </div>
      </Card>

      <Card>
        {query.isLoading ? (
          <Loading label="Loading bookings…" />
        ) : query.isError ? (
          <div className="p-4">
            <ErrorNote message="Could not load bookings." />
          </div>
        ) : (query.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No bookings match these filters." hint="Try clearing the search or date range." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px]">
              <thead className="bg-gray-50">
                <tr>
                  <Th>Reference</Th>
                  <Th>Customer</Th>
                  <Th>Dates</Th>
                  <Th>Status</Th>
                  <Th>Payment</Th>
                  <Th className="text-right">Total</Th>
                  <Th className="text-right">Balance</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {query.data?.items.map((b) => (
                  <tr
                    key={b.id}
                    className="cursor-pointer hover:bg-gray-50"
                    onClick={() => openBooking(b.id)}
                  >
                    <Td className="font-medium text-indigo-600">{b.reference}</Td>
                    <Td>
                      <div>{b.contact_name || b.customer.full_name}</div>
                      <div className="text-xs text-gray-400">{b.customer.phone}</div>
                    </Td>
                    <Td className="whitespace-nowrap text-xs text-gray-500">
                      {b.start_date} → {b.end_date}
                    </Td>
                    <Td>
                      <Pill value={b.status} />
                    </Td>
                    <Td>
                      <Pill value={b.payment_status} />
                    </Td>
                    <Td className="text-right">{formatMoney(b.total_amount)}</Td>
                    <Td className="text-right">{formatMoney(b.balance)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pagination
              total={query.data?.total ?? 0}
              limit={limit}
              offset={offset}
              onChange={setOffset}
            />
          </div>
        )}
      </Card>

      {openId != null && <BookingDetail id={openId} onClose={closeBooking} />}
    </div>
  )
}

// ------------------------------------------------------------------ detail
function BookingDetail({ id, onClose }: { id: number; onClose: () => void }) {
  const { data: b, isLoading, isError } = useAdminBooking(id)
  const decision = useDecision()
  const payOnDelivery = usePayOnDelivery()
  const addPayment = useAddPayment()
  const refund = useRefundPayment()
  const voidPayment = useVoidPayment()
  const mpesa = useMpesaPrompt()

  const [note, setNote] = useState('')
  const [override, setOverride] = useState(false)

  const [method, setMethod] = useState<PaymentMethod>('cash')
  const [amount, setAmount] = useState('')
  const [reference, setReference] = useState('')
  const [payNote, setPayNote] = useState('')
  const [mpesaPhone, setMpesaPhone] = useState('')

  const [refundTarget, setRefundTarget] = useState<PaymentOut | null>(null)
  const [refundAmount, setRefundAmount] = useState('')
  const [refundReason, setRefundReason] = useState('')

  if (isLoading) {
    return (
      <Modal open title="Booking" onClose={onClose} wide>
        <Loading label="Loading booking…" />
      </Modal>
    )
  }
  if (isError || !b) {
    return (
      <Modal open title="Booking" onClose={onClose} wide>
        <ErrorNote message="Could not load this booking." />
      </Modal>
    )
  }

  const amountNum = amount.trim() ? Number(amount) : undefined

  const doAction = (action: DecisionAction) => {
    decision.mutate(
      { id, action, ...(note.trim() ? { note: note.trim() } : {}), override },
      {
        onSuccess: () => {
          toast.success(`Booking ${action === 'complete' ? 'completed' : action + 'd'}.`)
          setNote('')
          setOverride(false)
        },
        onError: (e) => toast.error(errText(e)),
      }
    )
  }

  const collect = (via: 'pod' | 'manual') => {
    if (via === 'manual' && (!amountNum || amountNum <= 0)) {
      toast.error('Enter the amount received.')
      return
    }
    const common = {
      id,
      ...(amountNum ? { amount: amountNum } : {}),
      method,
      ...(reference.trim() ? { reference: reference.trim() } : {}),
      ...(payNote.trim() ? { note: payNote.trim() } : {}),
    }
    const mutation = via === 'pod' ? payOnDelivery : addPayment
    mutation.mutate(common as never, {
      onSuccess: () => {
        toast.success(via === 'pod' ? 'Pay-on-delivery recorded.' : 'Payment recorded.')
        setAmount('')
        setReference('')
        setPayNote('')
      },
      onError: (e: unknown) => toast.error(errText(e)),
    })
  }

  const sendMpesa = () => {
    mpesa.mutate(
      { id, ...(amountNum ? { amount: amountNum } : {}), ...(mpesaPhone.trim() ? { phone: mpesaPhone.trim() } : {}) },
      {
        onSuccess: (r) => toast.success(r.message),
        onError: (e) => toast.error(errText(e)),
      }
    )
  }

  const doRefund = () => {
    if (!refundTarget) return
    refund.mutate(
      {
        id,
        paymentId: refundTarget.id,
        ...(refundAmount.trim() ? { amount: Number(refundAmount) } : {}),
        ...(refundReason.trim() ? { reason: refundReason.trim() } : {}),
      },
      {
        onSuccess: () => {
          toast.success('Refund recorded.')
          setRefundTarget(null)
          setRefundAmount('')
          setRefundReason('')
        },
        onError: (e) => toast.error(errText(e)),
      }
    )
  }

  const doVoid = (p: PaymentOut) => {
    if (!window.confirm(`Void the ${formatMoney(p.amount)} payment? This cannot be undone.`)) return
    voidPayment.mutate(
      { id, paymentId: p.id },
      { onSuccess: () => toast.success('Payment voided.'), onError: (e) => toast.error(errText(e)) }
    )
  }

  const canApprove = b.status === 'pending'
  const canReject = b.status === 'pending'
  const canComplete = b.status === 'approved'
  const canCancel = b.status === 'pending' || b.status === 'approved'

  return (
    <>
      <Modal
        open
        wide
        title={`Booking ${b.reference}`}
        onClose={onClose}
        footer={
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        }
      >
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <Pill value={b.status} />
            <Pill value={b.payment_status} />
            <span className="text-xs text-gray-400">Created {new Date(b.created_at).toLocaleString()}</span>
          </div>

          {b.hold_expires_at && b.status === 'pending' && (
            <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
              Hold expires {new Date(b.hold_expires_at).toLocaleString()}
            </p>
          )}

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Customer</h3>
              <p className="mt-1 text-sm font-medium text-gray-900">{b.contact_name || b.customer.full_name}</p>
              <p className="text-sm text-gray-600">{b.customer.phone}</p>
              {b.contact_email && <p className="text-sm text-gray-600">{b.contact_email}</p>}
            </div>
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Fulfilment</h3>
              <p className="mt-1 text-sm capitalize text-gray-900">{b.fulfilment}</p>
              {b.delivery_address && <p className="text-sm text-gray-600">{b.delivery_address}</p>}
            </div>
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Dates</h3>
              <p className="mt-1 text-sm text-gray-900">
                {b.start_date} → {b.end_date} ({b.rental_days} days)
              </p>
            </div>
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Promo</h3>
              <p className="mt-1 text-sm text-gray-900">{b.promo_code || '—'}</p>
            </div>
          </div>

          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Items</h3>
            <table className="w-full">
              <thead className="bg-gray-50">
                <tr>
                  <Th>Item</Th>
                  <Th className="text-right">Qty</Th>
                  <Th className="text-right">Unit</Th>
                  <Th className="text-right">Discount</Th>
                  <Th className="text-right">Line total</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {b.items.map((it, i) => (
                  <tr key={i}>
                    <Td>
                      {it.name}
                      {it.item_type === 'package' && <span className="ml-2 text-xs text-purple-600">package</span>}
                    </Td>
                    <Td className="text-right">{it.quantity}</Td>
                    <Td className="text-right">{formatMoney(it.unit_price)}</Td>
                    <Td className="text-right">{formatMoney(it.discount)}</Td>
                    <Td className="text-right font-medium">{formatMoney(it.line_total)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-lg bg-gray-50 p-4 text-sm">
            <div className="flex justify-between py-0.5">
              <span className="text-gray-500">Subtotal</span>
              <span>{formatMoney(b.subtotal)}</span>
            </div>
            <div className="flex justify-between py-0.5">
              <span className="text-gray-500">Discount</span>
              <span>−{formatMoney(b.discount_total)}</span>
            </div>
            <div className="flex justify-between py-0.5">
              <span className="text-gray-500">Tax</span>
              <span>{formatMoney(b.tax_amount)}</span>
            </div>
            <div className="mt-1 flex justify-between border-t border-gray-200 pt-1 font-semibold">
              <span>Total</span>
              <span>{formatMoney(b.total_amount)}</span>
            </div>
            <div className="flex justify-between py-0.5">
              <span className="text-gray-500">Paid</span>
              <span>{formatMoney(b.amount_paid)}</span>
            </div>
            <div className="flex justify-between py-0.5">
              <span className="text-gray-500">Balance</span>
              <span className="font-medium">{formatMoney(b.balance)}</span>
            </div>
            {b.refunded_amount > 0 && (
              <div className="flex justify-between py-0.5 text-gray-500">
                <span>Refunded</span>
                <span>{formatMoney(b.refunded_amount)}</span>
              </div>
            )}
          </div>

          {(b.notes || b.admin_note) && (
            <div className="grid gap-3 sm:grid-cols-2">
              {b.notes && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Customer notes</h3>
                  <p className="mt-1 whitespace-pre-wrap text-sm text-gray-700">{b.notes}</p>
                </div>
              )}
              {b.admin_note && (
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Admin note</h3>
                  <p className="mt-1 whitespace-pre-wrap text-sm text-gray-700">{b.admin_note}</p>
                </div>
              )}
            </div>
          )}

          {/* Decisions */}
          {(canApprove || canReject || canComplete || canCancel) && (
            <div className="rounded-lg border border-gray-200 p-4">
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Decision</h3>
              <Textarea
                placeholder="Note for the customer (optional)"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={500}
              />
              {canApprove && (
                <div className="mt-2">
                  <Checkbox
                    label="Override the expired hold"
                    checked={override}
                    onChange={(e) => setOverride(e.target.checked)}
                  />
                </div>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                {canApprove && (
                  <Button size="sm" onClick={() => doAction('approve')} disabled={decision.isPending}>
                    Approve
                  </Button>
                )}
                {canComplete && (
                  <Button size="sm" onClick={() => doAction('complete')} disabled={decision.isPending}>
                    Mark completed
                  </Button>
                )}
                {canReject && (
                  <Button size="sm" variant="danger" onClick={() => doAction('reject')} disabled={decision.isPending}>
                    Reject
                  </Button>
                )}
                {canCancel && (
                  <Button size="sm" variant="secondary" onClick={() => doAction('cancel')} disabled={decision.isPending}>
                    Cancel booking
                  </Button>
                )}
              </div>
            </div>
          )}

          {/* Payments */}
          <div className="rounded-lg border border-gray-200 p-4">
            <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-gray-500">Payments</h3>
            {b.payments.length === 0 ? (
              <p className="mb-3 text-sm text-gray-500">No payments recorded yet.</p>
            ) : (
              <div className="mb-4 overflow-x-auto">
                <table className="w-full min-w-[560px]">
                  <thead className="bg-gray-50">
                    <tr>
                      <Th>Amount</Th>
                      <Th>Method</Th>
                      <Th>Status</Th>
                      <Th>Reference</Th>
                      <Th>Refundable</Th>
                      <Th />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {b.payments.map((p) => (
                      <tr key={p.id}>
                        <Td className="font-medium">{formatMoney(p.amount)}</Td>
                        <Td className="capitalize">{p.method}</Td>
                        <Td>
                          <Pill value={p.status} />
                        </Td>
                        <Td className="text-xs">{p.reference || '—'}</Td>
                        <Td>{formatMoney(p.refundable_amount)}</Td>
                        <Td>
                          <div className="flex gap-2">
                            {p.status === 'confirmed' && p.refundable_amount > 0 && (
                              <Button size="sm" variant="secondary" onClick={() => setRefundTarget(p)}>
                                Refund
                              </Button>
                            )}
                            {p.status === 'confirmed' && (
                              <Button size="sm" variant="ghost" onClick={() => doVoid(p)}>
                                Void
                              </Button>
                            )}
                          </div>
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Amount" hint="Leave blank to settle the balance (pay on delivery).">
                <Input
                  type="number"
                  min="0"
                  step="0.01"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  placeholder={String(b.balance)}
                />
              </Field>
              <Field label="Method">
                <Select value={method} onChange={(e) => setMethod(e.target.value as PaymentMethod)}>
                  <option value="cash">Cash</option>
                  <option value="mpesa">M-Pesa</option>
                  <option value="bank">Bank</option>
                  <option value="other">Other</option>
                </Select>
              </Field>
              <Field label="Reference" hint="Optional M-Pesa code / receipt.">
                <Input value={reference} onChange={(e) => setReference(e.target.value)} maxLength={80} />
              </Field>
              <Field label="Note">
                <Input value={payNote} onChange={(e) => setPayNote(e.target.value)} maxLength={500} />
              </Field>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                size="sm"
                onClick={() => collect('pod')}
                disabled={payOnDelivery.isPending || b.balance <= 0}
              >
                Collect pay-on-delivery
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => collect('manual')}
                disabled={addPayment.isPending || b.balance <= 0}
              >
                Record payment
              </Button>
            </div>

            <div className="mt-4 border-t border-gray-100 pt-3">
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">M-Pesa prompt</h4>
              <div className="flex flex-wrap items-end gap-2">
                <Input
                  className="max-w-[200px]"
                  placeholder="Phone (optional)"
                  value={mpesaPhone}
                  onChange={(e) => setMpesaPhone(e.target.value)}
                />
                <Button size="sm" variant="secondary" onClick={sendMpesa} disabled={mpesa.isPending}>
                  Send prompt
                </Button>
              </div>
              <p className="mt-1 text-xs text-gray-400">Requires the M-Pesa settings to be configured.</p>
            </div>
          </div>

          {/* History */}
          {b.history.length > 0 && (
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-gray-500">Status history</h3>
              <ul className="space-y-1 text-sm">
                {b.history.map((h, i) => (
                  <li key={i} className="flex flex-wrap gap-2 text-gray-600">
                    <span className="text-xs text-gray-400">{new Date(h.created_at).toLocaleString()}</span>
                    <span>
                      {h.from_status ? `${h.from_status} → ` : ''}
                      <span className="font-medium text-gray-800">{h.to_status}</span>
                    </span>
                    <span className="text-xs text-gray-400">by {h.changed_by}</span>
                    {h.note && <span className="text-xs italic text-gray-500">“{h.note}”</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </Modal>

      {refundTarget && (
        <Modal
          open
          title={`Refund payment #${refundTarget.id}`}
          onClose={() => setRefundTarget(null)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setRefundTarget(null)}>
                Cancel
              </Button>
              <Button variant="danger" onClick={doRefund} disabled={refund.isPending}>
                Refund
              </Button>
            </>
          }
        >
          <div className="space-y-3">
            <p className="text-sm text-gray-600">
              Refundable: <strong>{formatMoney(refundTarget.refundable_amount)}</strong>. Leave the amount blank to
              refund what is left.
            </p>
            <Field label="Amount">
              <Input
                type="number"
                min="0"
                step="0.01"
                value={refundAmount}
                onChange={(e) => setRefundAmount(e.target.value)}
                placeholder={String(refundTarget.refundable_amount)}
              />
            </Field>
            <Field label="Reason">
              <Input value={refundReason} onChange={(e) => setRefundReason(e.target.value)} maxLength={300} />
            </Field>
          </div>
        </Modal>
      )}
    </>
  )
}
