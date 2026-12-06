import React, { useState } from 'react'
import { toast } from 'sonner'
import { useAdminEquipment, useDeleteEquipment, useSaveEquipment } from '@/lib/adminApi'
import { formatMoney } from '@/lib/money'
import { isApiError } from '@/lib/errors'
import type { EquipmentOut } from '@/lib/adminTypes'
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
  name: string
  description: string
  category: string
  image_url: string
  gallery: string
  price_per_day: string
  total_units: string
  is_active: boolean
  sort_order: string
}

const EMPTY: FormState = {
  name: '',
  description: '',
  category: 'General',
  image_url: '',
  gallery: '',
  price_per_day: '',
  total_units: '1',
  is_active: true,
  sort_order: '0',
}

export default function AdminEquipment() {
  const [q, setQ] = useState('')
  const [active, setActive] = useState<boolean | ''>('')
  const [sort, setSort] = useState<'default' | 'price_asc' | 'price_desc' | 'name' | 'newest'>('default')
  const [offset, setOffset] = useState(0)
  const limit = 25

  const query = useAdminEquipment({
    ...(q.trim() ? { q: q.trim() } : {}),
    ...(active === '' ? {} : { active }),
    sort,
    limit,
    offset,
  })
  const save = useSaveEquipment()
  const remove = useDeleteEquipment()

  const [editing, setEditing] = useState<EquipmentOut | null>(null)
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState<FormState>(EMPTY)
  const [formError, setFormError] = useState('')

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY)
    setFormError('')
    setOpen(true)
  }
  const openEdit = (e: EquipmentOut) => {
    setEditing(e)
    setForm({
      name: e.name,
      description: e.description,
      category: e.category,
      image_url: e.image_url ?? '',
      gallery: e.gallery.join('\n'),
      price_per_day: String(e.price_per_day),
      total_units: String(e.total_units),
      is_active: e.is_active,
      sort_order: String(e.sort_order),
    })
    setFormError('')
    setOpen(true)
  }

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault()
    setFormError('')
    const price = Number(form.price_per_day)
    const units = Number(form.total_units)
    if (!form.name.trim()) return setFormError('Name is required.')
    if (!Number.isFinite(price) || price < 0) return setFormError('Enter a valid price per day.')
    if (!Number.isInteger(units) || units < 0) return setFormError('Total units must be a whole number.')

    const body: Record<string, unknown> = {
      name: form.name.trim(),
      description: form.description,
      category: form.category.trim() || 'General',
      image_url: form.image_url.trim() || null,
      gallery: form.gallery
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean),
      price_per_day: price,
      total_units: units,
      is_active: form.is_active,
      sort_order: Number(form.sort_order) || 0,
    }

    save.mutate(
      { ...(editing ? { id: editing.id } : {}), body },
      {
        onSuccess: () => {
          toast.success(editing ? 'Equipment updated.' : 'Equipment created.')
          setOpen(false)
        },
        onError: (e) => setFormError(isApiError(e) ? e.detail : 'Could not save equipment.'),
      }
    )
  }

  const doDelete = (e: EquipmentOut) => {
    if (!window.confirm(`Delete “${e.name}”? This cannot be undone.`)) return
    remove.mutate(e.id, {
      onSuccess: () => toast.success('Equipment deleted.'),
      onError: (err) => toast.error(isApiError(err) ? err.detail : 'Could not delete equipment.'),
    })
  }

  return (
    <div>
      <PageHeader
        title="Equipment"
        subtitle="Manage what the business hires out, its price and how many units you own."
        actions={<Button onClick={openCreate}>Add equipment</Button>}
      />

      <Card className="mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Search">
            <Input
              placeholder="Name or description"
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setOffset(0)
              }}
            />
          </Field>
          <Field label="Availability">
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
          <Field label="Sort">
            <Select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
              <option value="default">Default order</option>
              <option value="name">Name</option>
              <option value="price_asc">Price ↑</option>
              <option value="price_desc">Price ↓</option>
              <option value="newest">Newest</option>
            </Select>
          </Field>
        </div>
      </Card>

      <Card>
        {query.isLoading ? (
          <Loading label="Loading equipment…" />
        ) : query.isError ? (
          <div className="p-4">
            <ErrorNote message="Could not load equipment." />
          </div>
        ) : (query.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No equipment yet." hint="Add your first item to start taking bookings." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px]">
              <thead className="bg-gray-50">
                <tr>
                  <Th>Name</Th>
                  <Th>Category</Th>
                  <Th className="text-right">Price/day</Th>
                  <Th className="text-right">Units</Th>
                  <Th>State</Th>
                  <Th />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {query.data?.items.map((e) => (
                  <tr key={e.id} className="hover:bg-gray-50">
                    <Td>
                      <div className="font-medium text-gray-900">{e.name}</div>
                      <div className="text-xs text-gray-400">#{e.id}</div>
                    </Td>
                    <Td>{e.category}</Td>
                    <Td className="text-right">{formatMoney(e.price_per_day)}</Td>
                    <Td className="text-right">{e.total_units}</Td>
                    <Td>{e.is_active ? 'Active' : 'Inactive'}</Td>
                    <Td>
                      <div className="flex justify-end gap-2">
                        <Button size="sm" variant="secondary" onClick={() => openEdit(e)}>
                          Edit
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => doDelete(e)}>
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

      <Modal open={open} title={editing ? 'Edit equipment' : 'Add equipment'} onClose={() => setOpen(false)} wide>
        <form onSubmit={submit} className="space-y-3">
          {formError && <ErrorNote message={formError} />}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name">
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </Field>
            <Field label="Category">
              <Input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
            </Field>
            <Field label="Price per day (KES)">
              <Input
                type="number"
                min="0"
                step="0.01"
                value={form.price_per_day}
                onChange={(e) => setForm({ ...form, price_per_day: e.target.value })}
                required
              />
            </Field>
            <Field label="Total units owned">
              <Input
                type="number"
                min="0"
                step="1"
                value={form.total_units}
                onChange={(e) => setForm({ ...form, total_units: e.target.value })}
                required
              />
            </Field>
            <Field label="Sort order" hint="Lower numbers appear first.">
              <Input
                type="number"
                min="0"
                step="1"
                value={form.sort_order}
                onChange={(e) => setForm({ ...form, sort_order: e.target.value })}
              />
            </Field>
            <div className="flex items-end pb-2">
              <Checkbox
                label="Active (visible to customers)"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
            </div>
          </div>
          <Field label="Main image URL">
            <Input value={form.image_url} onChange={(e) => setForm({ ...form, image_url: e.target.value })} />
          </Field>
          <Field label="Gallery URLs" hint="One per line.">
            <Textarea value={form.gallery} onChange={(e) => setForm({ ...form, gallery: e.target.value })} />
          </Field>
          <Field label="Description">
            <Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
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
