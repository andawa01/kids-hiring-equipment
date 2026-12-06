import React, { useState } from 'react'
import { toast } from 'sonner'
import {
  useAdminOffers,
  useAdminPackages,
  useAllEquipment,
  useDeleteOffer,
  useSaveOffer,
} from '@/lib/adminApi'
import { formatMoney } from '@/lib/money'
import { isApiError } from '@/lib/errors'
import type { DiscountType, OfferOut, OfferScope } from '@/lib/adminTypes'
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
  Select,
  Td,
  Textarea,
  Th,
} from '@/components/admin/ui'

interface FormState {
  title: string
  code: string
  description: string
  discount_type: DiscountType
  discount_value: string
  max_discount: string
  min_subtotal: string
  applies_to: OfferScope
  equipment_id: string
  package_id: string
  starts_on: string
  ends_on: string
  is_active: boolean
}

const EMPTY: FormState = {
  title: '',
  code: '',
  description: '',
  discount_type: 'percent',
  discount_value: '',
  max_discount: '',
  min_subtotal: '',
  applies_to: 'all',
  equipment_id: '',
  package_id: '',
  starts_on: '',
  ends_on: '',
  is_active: true,
}

export default function AdminOffers() {
  const [active, setActive] = useState<boolean | ''>('')
  const [offset, setOffset] = useState(0)
  const limit = 25

  const query = useAdminOffers({ ...(active === '' ? {} : { active }), limit, offset })
  const equipment = useAllEquipment()
  const packages = useAdminPackages({ limit: 200, offset: 0 })
  const save = useSaveOffer()
  const remove = useDeleteOffer()

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<OfferOut | null>(null)
  const [form, setForm] = useState<FormState>(EMPTY)
  const [formError, setFormError] = useState('')

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY)
    setFormError('')
    setOpen(true)
  }
  const openEdit = (o: OfferOut) => {
    setEditing(o)
    setForm({
      title: o.title,
      code: o.code ?? '',
      description: o.description,
      discount_type: o.discount_type,
      discount_value: String(o.discount_value),
      max_discount: o.max_discount != null ? String(o.max_discount) : '',
      min_subtotal: o.min_subtotal != null ? String(o.min_subtotal) : '',
      applies_to: o.applies_to,
      equipment_id: o.equipment_id != null ? String(o.equipment_id) : '',
      package_id: o.package_id != null ? String(o.package_id) : '',
      starts_on: o.starts_on ?? '',
      ends_on: o.ends_on ?? '',
      is_active: o.is_active,
    })
    setFormError('')
    setOpen(true)
  }

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault()
    setFormError('')
    const value = Number(form.discount_value)
    if (!form.title.trim()) return setFormError('Title is required.')
    if (!Number.isFinite(value) || value <= 0) return setFormError('Enter a positive discount value.')
    if (form.discount_type === 'percent' && value > 100) return setFormError('A percentage cannot exceed 100.')

    const body: Record<string, unknown> = {
      title: form.title.trim(),
      code: form.code.trim() ? form.code.trim().toUpperCase() : null,
      description: form.description,
      discount_type: form.discount_type,
      discount_value: value,
      max_discount: form.max_discount.trim() ? Number(form.max_discount) : null,
      min_subtotal: form.min_subtotal.trim() ? Number(form.min_subtotal) : null,
      applies_to: form.applies_to,
      equipment_id: form.applies_to === 'equipment' && form.equipment_id ? Number(form.equipment_id) : null,
      package_id: form.applies_to === 'package' && form.package_id ? Number(form.package_id) : null,
      starts_on: form.starts_on || null,
      ends_on: form.ends_on || null,
      is_active: form.is_active,
    }

    save.mutate(
      { ...(editing ? { id: editing.id } : {}), body },
      {
        onSuccess: () => {
          toast.success(editing ? 'Offer updated.' : 'Offer created.')
          setOpen(false)
        },
        onError: (e) => setFormError(isApiError(e) ? e.detail : 'Could not save the offer.'),
      }
    )
  }

  const doDelete = (o: OfferOut) => {
    if (!window.confirm(`Delete the offer “${o.title}”?`)) return
    remove.mutate(o.id, {
      onSuccess: () => toast.success('Offer deleted.'),
      onError: (e) => toast.error(isApiError(e) ? e.detail : 'Could not delete the offer.'),
    })
  }

  return (
    <div>
      <PageHeader
        title="Offers"
        subtitle="Automatic discounts and promo codes. A code only applies when the customer enters it."
        actions={<Button onClick={openCreate}>Add offer</Button>}
      />

      <Card className="mb-4 p-4">
        <div className="max-w-xs">
          <Field label="State">
            <Select
              value={active === '' ? '' : String(active)}
              onChange={(e) => {
                setActive(e.target.value === '' ? '' : e.target.value === 'true')
                setOffset(0)
              }}
            >
              <option value="">All</option>
              <option value="true">Active</option>
              <option value="false">Inactive</option>
            </Select>
          </Field>
        </div>
      </Card>

      <Card>
        {query.isLoading ? (
          <Loading label="Loading offers…" />
        ) : query.isError ? (
          <div className="p-4">
            <ErrorNote message="Could not load offers." />
          </div>
        ) : (query.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No offers yet." hint="Create a discount to boost bookings." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px]">
              <thead className="bg-gray-50">
                <tr>
                  <Th>Offer</Th>
                  <Th>Discount</Th>
                  <Th>Scope</Th>
                  <Th>Window</Th>
                  <Th>State</Th>
                  <Th />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {query.data?.items.map((o) => (
                  <tr key={o.id} className="hover:bg-gray-50">
                    <Td>
                      <div className="font-medium text-gray-900">{o.title}</div>
                      {o.code && <div className="text-xs font-mono text-indigo-600">{o.code}</div>}
                    </Td>
                    <Td>
                      {o.discount_type === 'percent' ? `${o.discount_value}%` : formatMoney(o.discount_value)}
                      {o.max_discount != null && (
                        <div className="text-xs text-gray-400">max {formatMoney(o.max_discount)}</div>
                      )}
                    </Td>
                    <Td className="capitalize">{o.applies_to}</Td>
                    <Td className="text-xs text-gray-500">
                      {o.starts_on || '—'} → {o.ends_on || '—'}
                    </Td>
                    <Td>{o.is_active ? 'Active' : 'Inactive'}</Td>
                    <Td>
                      <div className="flex justify-end gap-2">
                        <Button size="sm" variant="secondary" onClick={() => openEdit(o)}>
                          Edit
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => doDelete(o)}>
                          Delete
                        </Button>
                      </div>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pagination total={query.data?.total ?? 0} limit={limit} offset={offset} onChange={setOffset} />
          </div>
        )}
      </Card>

      <Modal open={open} title={editing ? 'Edit offer' : 'Add offer'} onClose={() => setOpen(false)} wide>
        <form onSubmit={submit} className="space-y-3">
          {formError && <ErrorNote message={formError} />}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Title">
              <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
            </Field>
            <Field label="Promo code" hint="Optional. 3–32 letters/digits; applied only when entered.">
              <Input
                value={form.code}
                onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
                placeholder="PARTY20"
              />
            </Field>
            <Field label="Discount type">
              <Select
                value={form.discount_type}
                onChange={(e) => setForm({ ...form, discount_type: e.target.value as DiscountType })}
              >
                <option value="percent">Percent</option>
                <option value="fixed">Fixed amount (KES)</option>
              </Select>
            </Field>
            <Field label={form.discount_type === 'percent' ? 'Discount (%)' : 'Discount (KES)'}>
              <Input
                type="number"
                min="0"
                step="0.01"
                value={form.discount_value}
                onChange={(e) => setForm({ ...form, discount_value: e.target.value })}
                required
              />
            </Field>
            <Field label="Maximum discount (KES)" hint="Cap for percentage offers. Optional.">
              <Input
                type="number"
                min="0"
                step="0.01"
                value={form.max_discount}
                onChange={(e) => setForm({ ...form, max_discount: e.target.value })}
              />
            </Field>
            <Field label="Minimum subtotal (KES)" hint="Offer applies from this amount. Optional.">
              <Input
                type="number"
                min="0"
                step="0.01"
                value={form.min_subtotal}
                onChange={(e) => setForm({ ...form, min_subtotal: e.target.value })}
              />
            </Field>
            <Field label="Applies to">
              <Select
                value={form.applies_to}
                onChange={(e) => setForm({ ...form, applies_to: e.target.value as OfferScope })}
              >
                <option value="all">Whole booking</option>
                <option value="equipment">Equipment</option>
                <option value="package">Packages</option>
              </Select>
            </Field>
            {form.applies_to === 'equipment' && (
              <Field label="Target equipment" hint="Leave blank for all equipment.">
                <Select
                  value={form.equipment_id}
                  onChange={(e) => setForm({ ...form, equipment_id: e.target.value })}
                >
                  <option value="">All equipment</option>
                  {equipment.data?.items.map((eq) => (
                    <option key={eq.id} value={eq.id}>
                      {eq.name}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            {form.applies_to === 'package' && (
              <Field label="Target package" hint="Leave blank for all packages.">
                <Select value={form.package_id} onChange={(e) => setForm({ ...form, package_id: e.target.value })}>
                  <option value="">All packages</option>
                  {packages.data?.items.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
            <Field label="Starts on" hint="Optional.">
              <Input
                type="date"
                value={form.starts_on}
                onChange={(e) => setForm({ ...form, starts_on: e.target.value })}
              />
            </Field>
            <Field label="Ends on" hint="Optional (inclusive).">
              <Input
                type="date"
                value={form.ends_on}
                onChange={(e) => setForm({ ...form, ends_on: e.target.value })}
              />
            </Field>
          </div>
          <Field label="Description">
            <Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
          <Checkbox
            label="Active"
            checked={form.is_active}
            onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={save.isPending}>
              {save.isPending ? 'Saving…' : 'Save'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
