import React, { useState } from 'react'
import { toast } from 'sonner'
import {
  useAdminPackages,
  useAllEquipment,
  useDeletePackage,
  useSavePackage,
} from '@/lib/adminApi'
import { formatMoney } from '@/lib/money'
import { isApiError } from '@/lib/errors'
import type { AgeCategory, PackageOut } from '@/lib/adminTypes'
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

const AGES: AgeCategory[] = ['kids', 'teenagers', 'youths', 'adults', 'elderly']

interface ItemRow {
  equipment_id: string
  quantity: string
}

interface FormState {
  name: string
  description: string
  age_category: AgeCategory
  price: string
  image_url: string
  is_active: boolean
  sort_order: string
  items: ItemRow[]
}

const EMPTY: FormState = {
  name: '',
  description: '',
  age_category: 'kids',
  price: '',
  image_url: '',
  is_active: true,
  sort_order: '0',
  items: [{ equipment_id: '', quantity: '1' }],
}

export default function AdminPackages() {
  const [q, setQ] = useState('')
  const [age, setAge] = useState('')
  const [active, setActive] = useState<boolean | ''>('')
  const [offset, setOffset] = useState(0)
  const limit = 25

  const query = useAdminPackages({
    ...(q.trim() ? { q: q.trim() } : {}),
    ...(age ? { age_category: age } : {}),
    ...(active === '' ? {} : { active }),
    limit,
    offset,
  })
  const equipment = useAllEquipment()
  const save = useSavePackage()
  const remove = useDeletePackage()

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<PackageOut | null>(null)
  const [form, setForm] = useState<FormState>(EMPTY)
  const [formError, setFormError] = useState('')

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY)
    setFormError('')
    setOpen(true)
  }
  const openEdit = (p: PackageOut) => {
    setEditing(p)
    setForm({
      name: p.name,
      description: p.description,
      age_category: p.age_category,
      price: String(p.price),
      image_url: p.image_url ?? '',
      is_active: p.is_active,
      sort_order: String(p.sort_order),
      items:
        p.items.length > 0
          ? p.items.map((i) => ({ equipment_id: String(i.equipment_id), quantity: String(i.quantity) }))
          : [{ equipment_id: '', quantity: '1' }],
    })
    setFormError('')
    setOpen(true)
  }

  const setItem = (idx: number, patch: Partial<ItemRow>) => {
    setForm((f) => ({ ...f, items: f.items.map((it, i) => (i === idx ? { ...it, ...patch } : it)) }))
  }

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault()
    setFormError('')
    const price = Number(form.price)
    if (!form.name.trim()) return setFormError('Name is required.')
    if (!Number.isFinite(price) || price <= 0) return setFormError('Enter a valid package price.')
    const items = form.items
      .filter((i) => i.equipment_id)
      .map((i) => ({ equipment_id: Number(i.equipment_id), quantity: Math.max(1, Number(i.quantity) || 1) }))
    if (items.length === 0) return setFormError('Add at least one item to the package.')

    const body: Record<string, unknown> = {
      name: form.name.trim(),
      description: form.description,
      age_category: form.age_category,
      price,
      image_url: form.image_url.trim() || null,
      is_active: form.is_active,
      sort_order: Number(form.sort_order) || 0,
      items,
    }

    save.mutate(
      { ...(editing ? { id: editing.id } : {}), body },
      {
        onSuccess: () => {
          toast.success(editing ? 'Package updated.' : 'Package created.')
          setOpen(false)
        },
        onError: (e) => setFormError(isApiError(e) ? e.detail : 'Could not save the package.'),
      }
    )
  }

  const doDelete = (p: PackageOut) => {
    if (!window.confirm(`Delete “${p.name}”?`)) return
    remove.mutate(p.id, {
      onSuccess: () => toast.success('Package deleted.'),
      onError: (e) => toast.error(isApiError(e) ? e.detail : 'Could not delete the package.'),
    })
  }

  return (
    <div>
      <PageHeader
        title="Packages"
        subtitle="Bundle items for an age group at a single price."
        actions={<Button onClick={openCreate}>Add package</Button>}
      />

      <Card className="mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Search">
            <Input
              placeholder="Package name"
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setOffset(0)
              }}
            />
          </Field>
          <Field label="Age group">
            <Select
              value={age}
              onChange={(e) => {
                setAge(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All age groups</option>
              {AGES.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </Select>
          </Field>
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
          <Loading label="Loading packages…" />
        ) : query.isError ? (
          <div className="p-4">
            <ErrorNote message="Could not load packages." />
          </div>
        ) : (query.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No packages yet." hint="Bundle equipment into a package your customers can book." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px]">
              <thead className="bg-gray-50">
                <tr>
                  <Th>Package</Th>
                  <Th>Age</Th>
                  <Th className="text-right">Price</Th>
                  <Th>Contents</Th>
                  <Th>State</Th>
                  <Th />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {query.data?.items.map((p) => (
                  <tr key={p.id} className="hover:bg-gray-50">
                    <Td>
                      <div className="font-medium text-gray-900">{p.name}</div>
                      <div className="text-xs text-gray-400">#{p.id}</div>
                    </Td>
                    <Td className="capitalize">{p.age_category}</Td>
                    <Td className="text-right">{formatMoney(p.price)}</Td>
                    <Td className="text-xs text-gray-500">
                      {p.items.map((i) => `${i.quantity}× ${i.equipment_name}`).join(', ') || '—'}
                    </Td>
                    <Td>
                      <div>{p.is_active ? 'Active' : 'Inactive'}</div>
                      {!p.is_bookable && <div className="text-xs text-red-500">Not bookable</div>}
                    </Td>
                    <Td>
                      <div className="flex justify-end gap-2">
                        <Button size="sm" variant="secondary" onClick={() => openEdit(p)}>
                          Edit
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => doDelete(p)}>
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

      <Modal open={open} title={editing ? 'Edit package' : 'Add package'} onClose={() => setOpen(false)} wide>
        <form onSubmit={submit} className="space-y-3">
          {formError && <ErrorNote message={formError} />}
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name">
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </Field>
            <Field label="Age group">
              <Select
                value={form.age_category}
                onChange={(e) => setForm({ ...form, age_category: e.target.value as AgeCategory })}
              >
                {AGES.map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Price (KES)">
              <Input
                type="number"
                min="0"
                step="0.01"
                value={form.price}
                onChange={(e) => setForm({ ...form, price: e.target.value })}
                required
              />
            </Field>
            <Field label="Sort order">
              <Input
                type="number"
                min="0"
                step="1"
                value={form.sort_order}
                onChange={(e) => setForm({ ...form, sort_order: e.target.value })}
              />
            </Field>
          </div>
          <Field label="Image URL">
            <Input value={form.image_url} onChange={(e) => setForm({ ...form, image_url: e.target.value })} />
          </Field>
          <Field label="Description">
            <Textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700">Items</span>
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => setForm((f) => ({ ...f, items: [...f.items, { equipment_id: '', quantity: '1' }] }))}
              >
                Add item
              </Button>
            </div>
            {equipment.isLoading ? (
              <p className="text-xs text-gray-500">Loading equipment…</p>
            ) : (
              <div className="space-y-2">
                {form.items.map((it, idx) => (
                  <div key={idx} className="flex gap-2">
                    <Select
                      value={it.equipment_id}
                      onChange={(e) => setItem(idx, { equipment_id: e.target.value })}
                    >
                      <option value="">Select equipment…</option>
                      {equipment.data?.items.map((eq) => (
                        <option key={eq.id} value={eq.id}>
                          {eq.name}
                          {!eq.is_active ? ' (inactive)' : ''}
                        </option>
                      ))}
                    </Select>
                    <Input
                      type="number"
                      min="1"
                      step="1"
                      className="w-24"
                      value={it.quantity}
                      onChange={(e) => setItem(idx, { quantity: e.target.value })}
                    />
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() =>
                        setForm((f) => ({
                          ...f,
                          items: f.items.length > 1 ? f.items.filter((_, i) => i !== idx) : f.items,
                        }))
                      }
                    >
                      ✕
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </div>

          <Checkbox
            label="Active (visible to customers)"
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
