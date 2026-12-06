import React from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, CalendarClock, CheckCircle2, Clock, Wallet } from 'lucide-react'
import { useAdminBookings, useDashboard, useIntegrity } from '@/lib/adminApi'
import { formatMoney } from '@/lib/money'
import { Card, ErrorNote, Loading, PageHeader, Td, Th } from '@/components/admin/ui'

function Stat({
  label,
  value,
  icon: Icon,
  tone,
}: {
  label: string
  value: string
  icon: React.ComponentType<{ className?: string }>
  tone: string
}) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</p>
          <p className="mt-2 text-2xl font-bold text-gray-900">{value}</p>
        </div>
        <span className={`rounded-lg p-2 ${tone}`}>
          <Icon className="h-5 w-5" />
        </span>
      </div>
    </Card>
  )
}

export default function AdminDashboard() {
  const dash = useDashboard()
  const pending = useAdminBookings({ status: 'pending', limit: 5, offset: 0, sort: 'created_desc' })
  const integrity = useIntegrity()

  if (dash.isLoading) return <Loading label="Loading dashboard…" />
  if (dash.isError || !dash.data) return <ErrorNote message="Could not load the dashboard." />

  const d = dash.data

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="A quick read on what needs your attention today."
        actions={
          <Link
            to="/admin/bookings?status=pending"
            className="inline-flex h-10 items-center rounded-lg bg-indigo-600 px-4 text-sm font-medium text-white hover:bg-indigo-700"
          >
            Review requests
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat
          label="Pending requests"
          value={String(d.pending_requests)}
          icon={Clock}
          tone="bg-amber-100 text-amber-700"
        />
        <Stat
          label="Upcoming (14 days)"
          value={String(d.upcoming_bookings)}
          icon={CalendarClock}
          tone="bg-indigo-100 text-indigo-700"
        />
        <Stat
          label="Revenue this month"
          value={formatMoney(d.revenue_this_month)}
          icon={Wallet}
          tone="bg-green-100 text-green-700"
        />
        <Stat
          label="Outstanding balance"
          value={formatMoney(d.outstanding_balance)}
          icon={AlertCircle}
          tone="bg-red-100 text-red-700"
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="flex items-center justify-between border-b border-gray-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-gray-900">Latest requests</h2>
            <Link to="/admin/bookings" className="text-xs font-medium text-indigo-600 hover:text-indigo-700">
              View all
            </Link>
          </div>
          {pending.isLoading ? (
            <Loading label="Loading requests…" />
          ) : (pending.data?.items.length ?? 0) === 0 ? (
            <p className="px-4 py-10 text-center text-sm text-gray-500">No pending requests. 🎉</p>
          ) : (
            <table className="w-full">
              <thead className="bg-gray-50">
                <tr>
                  <Th>Reference</Th>
                  <Th>Customer</Th>
                  <Th>Dates</Th>
                  <Th className="text-right">Total</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {pending.data?.items.map((b) => (
                  <tr key={b.id} className="hover:bg-gray-50">
                    <Td>
                      <Link to={`/admin/bookings?open=${b.id}`} className="font-medium text-indigo-600 hover:underline">
                        {b.reference}
                      </Link>
                    </Td>
                    <Td>{b.contact_name || b.customer.full_name}</Td>
                    <Td className="whitespace-nowrap text-xs text-gray-500">
                      {b.start_date} → {b.end_date}
                    </Td>
                    <Td className="text-right font-medium">{formatMoney(b.total_amount)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>

        <div className="space-y-6">
          <Card>
            <div className="border-b border-gray-200 px-4 py-3">
              <h2 className="text-sm font-semibold text-gray-900">Equipment out today</h2>
            </div>
            {d.equipment_out_today.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-gray-500">Nothing is out today.</p>
            ) : (
              <ul className="divide-y divide-gray-100">
                {d.equipment_out_today.map((e) => (
                  <li key={e.equipment_id} className="flex items-center justify-between px-4 py-3 text-sm">
                    <span className="text-gray-700">{e.name}</span>
                    <span className="font-semibold text-gray-900">{e.units} unit(s)</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-gray-900">Stock integrity</h2>
            {integrity.isLoading ? (
              <p className="mt-2 text-xs text-gray-500">Checking…</p>
            ) : integrity.data ? (
              <div className="mt-2 flex items-center gap-2 text-sm">
                {integrity.data.ok ? (
                  <>
                    <CheckCircle2 className="h-4 w-4 text-green-600" />
                    <span className="text-green-700">No overbookings found.</span>
                  </>
                ) : (
                  <>
                    <AlertCircle className="h-4 w-4 text-red-600" />
                    <span className="text-red-700">{integrity.data.overbookings.length} problem(s) found.</span>
                  </>
                )}
              </div>
            ) : (
              <p className="mt-2 text-xs text-gray-500">Could not check integrity.</p>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}
