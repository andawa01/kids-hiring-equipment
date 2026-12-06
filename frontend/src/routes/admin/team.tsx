import React, { useState } from 'react'
import { toast } from 'sonner'
import { useSaveAdmin, useTeam } from '@/lib/adminApi'
import { isApiError } from '@/lib/errors'
import type { AdminRole, AdminUser } from '@/lib/adminTypes'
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
  Select,
  Td,
  Th,
} from '@/components/admin/ui'

interface FormState {
  email: string
  full_name: string
  password: string
  role: AdminRole
  is_active: boolean
}

const EMPTY: FormState = {
  email: '',
  full_name: '',
  password: '',
  role: 'staff',
  is_active: true,
}

export default function AdminTeam() {
  const query = useTeam()
  const save = useSaveAdmin()

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<AdminUser | null>(null)
  const [form, setForm] = useState<FormState>(EMPTY)
  const [formError, setFormError] = useState('')

  const openCreate = () => {
    setEditing(null)
    setForm(EMPTY)
    setFormError('')
    setOpen(true)
  }
  const openEdit = (a: AdminUser) => {
    setEditing(a)
    setForm({ email: a.email, full_name: a.full_name, password: '', role: a.role, is_active: a.is_active })
    setFormError('')
    setOpen(true)
  }

  const submit = (ev: React.FormEvent) => {
    ev.preventDefault()
    setFormError('')
    if (!editing && !form.email.trim()) return setFormError('Email is required.')
    if (!editing && form.password.length < 10) return setFormError('Password must be at least 10 characters.')
    if (editing && form.password && form.password.length < 10) {
      return setFormError('New password must be at least 10 characters.')
    }

    const body: Record<string, unknown> = editing
      ? {
          full_name: form.full_name,
          role: form.role,
          is_active: form.is_active,
          ...(form.password ? { new_password: form.password } : {}),
        }
      : {
          email: form.email.trim(),
          full_name: form.full_name,
          password: form.password,
          role: form.role,
        }

    save.mutate(
      { ...(editing ? { id: editing.id } : {}), body },
      {
        onSuccess: () => {
          toast.success(editing ? 'Admin updated.' : 'Admin created.')
          setOpen(false)
        },
        onError: (e) => setFormError(isApiError(e) ? e.detail : 'Could not save the admin.'),
      }
    )
  }

  if (query.isLoading) return <Loading label="Loading team…" />

  return (
    <div>
      <PageHeader
        title="Team"
        subtitle="Only the owner can manage admin accounts."
        actions={<Button onClick={openCreate}>Add admin</Button>}
      />

      {query.isError ? (
        <ErrorNote message="Only the owner can view the team list." />
      ) : (
        <Card>
          {(query.data?.items.length ?? 0) === 0 ? (
            <EmptyState title="No admins found." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px]">
                <thead className="bg-gray-50">
                  <tr>
                    <Th>Email</Th>
                    <Th>Name</Th>
                    <Th>Role</Th>
                    <Th>State</Th>
                    <Th>Two-factor</Th>
                    <Th>Last login</Th>
                    <Th />
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {query.data?.items.map((a) => (
                    <tr key={a.id} className="hover:bg-gray-50">
                      <Td className="font-medium text-gray-900">{a.email}</Td>
                      <Td>{a.full_name || '—'}</Td>
                      <Td className="capitalize">{a.role}</Td>
                      <Td>{a.is_active ? 'Active' : 'Inactive'}</Td>
                      <Td>{a.totp_enabled ? 'On' : 'Off'}</Td>
                      <Td className="text-xs text-gray-500">
                        {a.last_login_at ? new Date(a.last_login_at).toLocaleString() : 'Never'}
                      </Td>
                      <Td>
                        <div className="flex justify-end">
                          <Button size="sm" variant="secondary" onClick={() => openEdit(a)}>
                            Edit
                          </Button>
                        </div>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      <Modal open={open} title={editing ? 'Edit admin' : 'Add admin'} onClose={() => setOpen(false)}>
        <form onSubmit={submit} className="space-y-3">
          {formError && <ErrorNote message={formError} />}
          {!editing && (
            <Field label="Email">
              <Input
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                required
              />
            </Field>
          )}
          <Field label="Full name">
            <Input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Role">
              <Select
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value as AdminRole })}
              >
                <option value="staff">Staff</option>
                <option value="owner">Owner</option>
              </Select>
            </Field>
            <Field label={editing ? 'New password (optional)' : 'Password'} hint="At least 10 characters.">
              <Input
                type="password"
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                required={!editing}
              />
            </Field>
          </div>
          {editing && (
            <Checkbox
              label="Active (can sign in)"
              checked={form.is_active}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            />
          )}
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
