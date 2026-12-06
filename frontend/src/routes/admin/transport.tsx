import React, { useState } from 'react'
import { toast } from 'sonner'
import { useAdminTransport, useDeleteTransport, useSaveTransport } from '@/lib/adminApi'
import { isApiError } from '@/lib/errors'
import type { TransportKind, TransportOut } from '@/lib/adminTypes'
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
  kind: TransportKind
  phone: string
  areas_served: string
  is_active: boolean
  sort_order: string
}

const EMPTY: FormState = {
  name: '',
  kind: 'driver',
  phone: '',
  areas_served: '',
  is_active: true,
  sort_order: '0',
}

export default function AdminTransport() {
  const [kind, setKind] = useState('')
  const [active, setActive] = useState<boolean | ''>('')
  const [offset, setOffset] = useState(0)
  const limit = 25

  const query = useAdminTransport({
    ...(kind ? { kind } : {}),
    ...(active === '' ? {} : { active }),
    limit,
    offset,
  })
  const save = useSaveTransport()
  const remove = useDeleteTransport()

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<TransportOut | null>(null)
  const [form, setForm] = useState<FormState>(EMPTY)
  const [formError, setFormError] = useState('')

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY)
    setFormError('')
    setOpen(true)
  }
  const openEdit = (t: TransportOut) => {
    setEditing(t)
    setForm({
      name: t.name,
      kind: t.kind,
      phone: t.phone,
      areas_served: t.areas_served,
      is_active: t.is_active,
      sort_order: String(t.sort_order),
    })
    setFormError('')
    setOpen(true)
  }

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault()
    setFormError('')
    if (!form.name.trim()) return setFormError('Name is required.')
    if (form.phone.trim().length < 7) return setFormError('Enter a valid phone number.')

    const body: Record<string, unknown> = {
      name: form.name.trim(),
      kind: form.kind,
      phone: form.phone.trim(),
      areas_served: form.areas_served,
      is_active: form.is_active,
      sort_order: Number(form.sort_order) || 0,
    }
    save.mutate(
      { ...(editing ? { id: editing.id } : {}), body },
      {
        onSuccess: () => {
          toast.success(editing ? 'Contact updated.' : 'Contact created.')
          setOpen(false)
        },
        onError: (e) => setFormError(isApiError(e) ? e.detail : 'Could not save the contact.'),
      }
    )
  }

  const doDelete = (t: TransportOut) => {
    if (!window.confirm(`Delete “${t.name}”?`)) return
    remove.mutate(t.id, {
      onSuccess: () => toast.success('Contact deleted.'),
      onError: (e) => toast.error(isApiError(e) ? e.detail : 'Could not delete the contact.'),
    })
  }

  return (
    <div>
      <PageHeader
        title="Transport"
        subtitle="Drivers and boda contacts customers can call for delivery."
        actions={<Button onClick={openCreate}>Add contact</Button>}
      />

      <Card className="mb-4 p-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Kind">
            <Select
              value={kind}
              onChange={(e) => {
                setKind(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All</option>
              <option value="driver">Driver</option>
              <option value="boda">Boda</option>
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
          <Loading label="Loading transport contacts…" />
        ) : query.isError ? (
          <div className="p-4">
            <ErrorNote message="Could not load transport contacts." />
          </div>
        ) : (query.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No transport contacts yet." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px]">
              <thead className="bg-gray-50">
                <tr>
                  <Th>Name</Th>
                  <Th>Kind</Th>
                  <Th>Phone</Th>
                  <Th>Areas</Th>
                  <Th>State</Th>
                  <Th />
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {query.data?.items.map((t) => (
                  <tr key={t.id} className="hover:bg-gray-50">
                    <Td className="font-medium text-gray-900">{t.name}</Td>
                    <Td className="capitalize">{t.kind}</Td>
                    <Td>
                      <a href={t.tel_link} className="text-indigo-600 hover:underline">
                        {t.phone}
                      </a>
                    </Td>
                    <Td className="max-w-[240px] truncate text-xs text-gray-500">{t.areas_served || '—'}</Td>
                    <Td>{t.is_active ? 'Active' : 'Inactive'}</Td>
                    <Td>
                      <div className="flex justify-end gap-2">
                        <Button size="sm" variant="secondary" onClick={() => openEdit(t)}>
                          Edit
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => doDelete(t)}>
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

      <Modal open={open} title={editing ? 'Edit contact' : 'Add contact'} onClose={() => setOpen(false)}>
        <form onSubmit={submit} className="space-y-3">
          {formError && <ErrorNote message={formError} />}
          <Field label="Name">
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Kind">
              <Select
                value={form.kind}
                onChange={(e) => setForm({ ...form, kind: e.target.value as TransportKind })}
              >
                <option value="driver">Driver</option>
                <option value="boda">Boda</option>
              </Select>
            </Field>
            <Field label="Phone">
              <Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} required />
            </Field>
          </div>
          <Field label="Areas served">
            <Textarea
              value={form.areas_served}
              onChange={(e) => setForm({ ...form, areas_served: e.target.value })}
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Sort order">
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
                label="Active"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
            </div>
          </div>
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
