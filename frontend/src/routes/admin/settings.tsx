import React, { useEffect, useMemo, useState } from 'react'
import { toast } from 'sonner'
import {
  useAddBlackout,
  useAdminSettings,
  useBlackouts,
  useDeleteBlackout,
  useSaveSettings,
} from '@/lib/adminApi'
import { isApiError } from '@/lib/errors'
import type { SettingsMap } from '@/lib/adminTypes'
import {
  Button,
  Card,
  EmptyState,
  ErrorNote,
  Field,
  Input,
  Loading,
  PageHeader,
  Select,
  Td,
  Th,
} from '@/components/admin/ui'

const TEXT_FIELDS: { key: string; label: string; hint?: string }[] = [
  { key: 'business_name', label: 'Business name' },
  { key: 'tagline', label: 'Tagline' },
  { key: 'phone', label: 'Phone' },
  { key: 'whatsapp_number', label: 'WhatsApp number', hint: '0712…, +254 712… or an international number.' },
  { key: 'business_email', label: 'Business email' },
  { key: 'address', label: 'Address' },
]

const SOCIAL_FIELDS: { key: string; label: string }[] = [
  { key: 'instagram_url', label: 'Instagram URL' },
  { key: 'facebook_url', label: 'Facebook URL' },
  { key: 'tiktok_url', label: 'TikTok URL' },
]

const NUMBER_FIELDS: { key: string; label: string; hint: string }[] = [
  { key: 'hold_minutes', label: 'Hold minutes', hint: '5–10080' },
  { key: 'min_lead_hours', label: 'Minimum lead hours', hint: '0–8760' },
  { key: 'max_advance_days', label: 'Maximum advance days', hint: '1–1095' },
  { key: 'cancel_cutoff_hours', label: 'Cancel cutoff hours', hint: '0–8760' },
  { key: 'tax_percent', label: 'Tax percent', hint: '0–100' },
  { key: 'deposit_percent', label: 'Deposit percent', hint: '0–100' },
]

export default function AdminSettings() {
  const settings = useAdminSettings()
  const save = useSaveSettings()
  const [form, setForm] = useState<SettingsMap>({})
  const [initial, setInitial] = useState<SettingsMap>({})
  const [error, setError] = useState('')

  useEffect(() => {
    if (settings.data) {
      setForm({ ...settings.data })
      setInitial({ ...settings.data })
    }
  }, [settings.data])

  const dirty = useMemo(() => {
    const out: SettingsMap = {}
    for (const [k, v] of Object.entries(form)) {
      if (initial[k] !== v) out[k] = v
    }
    return out
  }, [form, initial])

  const set = (key: string, value: string) => setForm((f) => ({ ...f, [key]: value }))

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    if (Object.keys(dirty).length === 0) {
      toast.info('No changes to save.')
      return
    }
    save.mutate(dirty, {
      onSuccess: (data) => {
        toast.success('Settings saved.')
        setForm({ ...data })
        setInitial({ ...data })
      },
      onError: (err) => setError(isApiError(err) ? err.detail : 'Could not save settings.'),
    })
  }

  if (settings.isLoading) return <Loading label="Loading settings…" />
  if (settings.isError) return <ErrorNote message="Could not load settings." />

  return (
    <div>
      <PageHeader title="Settings" subtitle="Public details, booking rules and payment options." />

      <form onSubmit={submit} className="space-y-6">
        {error && <ErrorNote message={error} />}

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold text-gray-900">Business details</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {TEXT_FIELDS.map((f) => (
              <Field key={f.key} label={f.label} hint={f.hint}>
                <Input value={form[f.key] ?? ''} onChange={(e) => set(f.key, e.target.value)} maxLength={500} />
              </Field>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold text-gray-900">Social links</h2>
          <div className="grid gap-3 sm:grid-cols-3">
            {SOCIAL_FIELDS.map((f) => (
              <Field key={f.key} label={f.label}>
                <Input value={form[f.key] ?? ''} onChange={(e) => set(f.key, e.target.value)} maxLength={500} />
              </Field>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold text-gray-900">Payments</h2>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Payment provider" hint="Pay on delivery or M-Pesa.">
              <Select
                value={form['payment_provider'] ?? 'pay_on_delivery'}
                onChange={(e) => set('payment_provider', e.target.value)}
              >
                <option value="pay_on_delivery">Pay on delivery</option>
                <option value="mpesa">M-Pesa</option>
              </Select>
            </Field>
            <Field label="M-Pesa paybill">
              <Input value={form['mpesa_paybill'] ?? ''} onChange={(e) => set('mpesa_paybill', e.target.value)} />
            </Field>
            <Field label="M-Pesa account name">
              <Input
                value={form['mpesa_account_name'] ?? ''}
                onChange={(e) => set('mpesa_account_name', e.target.value)}
              />
            </Field>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold text-gray-900">Booking rules</h2>
          <div className="grid gap-3 sm:grid-cols-3">
            {NUMBER_FIELDS.map((f) => (
              <Field key={f.key} label={f.label} hint={f.hint}>
                <Input
                  type="number"
                  step="1"
                  value={form[f.key] ?? ''}
                  onChange={(e) => set(f.key, e.target.value)}
                />
              </Field>
            ))}
          </div>
          <div className="mt-3 max-w-sm">
            <Field label="Owner notification email">
              <Input
                type="email"
                value={form['owner_notification_email'] ?? ''}
                onChange={(e) => set('owner_notification_email', e.target.value)}
              />
            </Field>
          </div>
        </Card>

        <div className="flex items-center gap-3">
          <Button type="submit" disabled={save.isPending || Object.keys(dirty).length === 0}>
            {save.isPending ? 'Saving…' : 'Save changes'}
          </Button>
          {Object.keys(dirty).length > 0 && (
            <button
              type="button"
              className="text-sm text-gray-500 hover:text-gray-700"
              onClick={() => setForm({ ...initial })}
            >
              Discard
            </button>
          )}
          <span className="text-xs text-gray-400">
            {Object.keys(dirty).length > 0 ? `${Object.keys(dirty).length} unsaved change(s)` : 'All changes saved'}
          </span>
        </div>
      </form>

      <BlackoutDates />
    </div>
  )
}

function BlackoutDates() {
  const query = useBlackouts()
  const add = useAddBlackout()
  const remove = useDeleteBlackout()
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!start || !end) {
      toast.error('Choose both dates.')
      return
    }
    add.mutate(
      { start_date: start, end_date: end },
      {
        onSuccess: () => {
          toast.success('Closed dates added.')
          setStart('')
          setEnd('')
        },
        onError: (err) => toast.error(isApiError(err) ? err.detail : 'Could not add the dates.'),
      }
    )
  }

  return (
    <Card className="mt-6 p-5">
      <h2 className="mb-1 text-sm font-semibold text-gray-900">Closed dates</h2>
      <p className="mb-4 text-xs text-gray-500">Customers cannot book these days (holidays, rest days).</p>

      <form onSubmit={submit} className="mb-4 flex flex-wrap items-end gap-2">
        <Field label="From">
          <Input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        </Field>
        <Field label="To (inclusive)">
          <Input type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        </Field>
        <Button type="submit" disabled={add.isPending}>
          Add
        </Button>
      </form>

      {query.isLoading ? (
        <p className="text-sm text-gray-500">Loading…</p>
      ) : (query.data?.items.length ?? 0) === 0 ? (
        <EmptyState title="No closed dates." />
      ) : (
        <table className="w-full">
          <thead className="bg-gray-50">
            <tr>
              <Th>From</Th>
              <Th>To</Th>
              <Th />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {query.data?.items.map((b) => (
              <tr key={b.id}>
                <Td>{b.start_date}</Td>
                <Td>{b.end_date}</Td>
                <Td>
                  <div className="flex justify-end">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        remove.mutate(b.id, {
                          onSuccess: () => toast.success('Removed.'),
                          onError: (e) => toast.error(isApiError(e) ? e.detail : 'Could not remove.'),
                        })
                      }
                    >
                      Remove
                    </Button>
                  </div>
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}
