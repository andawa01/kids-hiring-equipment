import React, { useState } from 'react'
import { Navigate, NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  Boxes,
  CalendarCheck,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Settings,
  Tag,
  Truck,
  Users,
  X,
} from 'lucide-react'
import { useLogout, useMe } from '@/lib/adminApi'
import { useAuth } from '@/stores/auth'
import { Button, Loading, cx } from './ui'

const NAV = [
  { to: '/admin', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/admin/bookings', label: 'Bookings', icon: CalendarCheck },
  { to: '/admin/equipment', label: 'Equipment', icon: Boxes },
  { to: '/admin/packages', label: 'Packages', icon: Package },
  { to: '/admin/offers', label: 'Offers', icon: Tag },
  { to: '/admin/transport', label: 'Transport', icon: Truck },
  { to: '/admin/settings', label: 'Settings', icon: Settings },
  { to: '/admin/team', label: 'Team', icon: Users },
]

function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const me = useMe()
  const logout = useLogout()
  const clearAuth = useAuth((s) => s.logout)
  const navigate = useNavigate()

  const handleLogout = () => {
    logout.mutate(undefined, {
      onSettled: () => {
        clearAuth()
        navigate('/admin/login', { replace: true })
      },
    })
  }

  return (
    <div className="flex h-full flex-col">
      <div className="px-5 py-5">
        <p className="text-lg font-bold text-white">PartyPlay</p>
        <p className="text-xs font-medium uppercase tracking-widest text-indigo-300">Admin</p>
      </div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-3">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cx(
                'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition',
                isActive ? 'bg-indigo-600 text-white' : 'text-indigo-100 hover:bg-indigo-800'
              )
            }
          >
            <Icon className="h-4 w-4" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="border-t border-indigo-800 px-4 py-4">
        {me.data && (
          <div className="mb-3">
            <p className="truncate text-sm font-medium text-white">{me.data.full_name || me.data.email}</p>
            <p className="truncate text-xs text-indigo-300">{me.data.email}</p>
            <p className="mt-1 text-[11px] uppercase tracking-wide text-indigo-400">{me.data.role}</p>
          </div>
        )}
        <Button
          variant="ghost"
          size="sm"
          className="w-full justify-start text-indigo-100 hover:bg-indigo-800 hover:text-white"
          onClick={handleLogout}
          disabled={logout.isPending}
        >
          <LogOut className="h-4 w-4" /> Sign out
        </Button>
      </div>
    </div>
  )
}

export default function AdminLayout() {
  const me = useMe()
  const [mobileOpen, setMobileOpen] = useState(false)

  if (me.isLoading) return <Loading label="Checking your session…" />
  if (me.isError) return <Navigate to="/admin/login" replace />

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 hidden w-60 bg-indigo-900 lg:block">
        <SidebarContent />
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-60 bg-indigo-900">
            <button
              type="button"
              aria-label="Close menu"
              className="absolute right-2 top-2 rounded p-2 text-indigo-200 hover:bg-indigo-800"
              onClick={() => setMobileOpen(false)}
            >
              <X className="h-5 w-5" />
            </button>
            <SidebarContent onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className="lg:pl-60">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-gray-200 bg-white px-4 lg:hidden">
          <button
            type="button"
            aria-label="Open menu"
            className="rounded-lg p-2 text-gray-600 hover:bg-gray-100"
            onClick={() => setMobileOpen(true)}
          >
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-semibold text-gray-900">PartyPlay Admin</span>
        </header>
        <main className="p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
