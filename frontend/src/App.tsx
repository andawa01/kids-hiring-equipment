import React from 'react'
import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import Index from './routes/index'
import EquipmentIndex from './routes/equipment/index'
import EquipmentDetail from './routes/equipment/[id]'
import PackagesIndex from './routes/packages/index'
import BookingForm from './routes/book'
import Lookup from './routes/lookup'
import Transport from './routes/transport'
import AdminLayout from './components/admin/AdminLayout'
import AdminLogin from './routes/admin/login'
import AdminDashboard from './routes/admin/dashboard'
import AdminBookings from './routes/admin/bookings'
import AdminEquipment from './routes/admin/equipment'
import AdminPackages from './routes/admin/packages'
import AdminOffers from './routes/admin/offers'
import AdminTransport from './routes/admin/transport'
import AdminSettings from './routes/admin/settings'
import AdminTeam from './routes/admin/team'

export default function App() {
  const router = createBrowserRouter([
    {
      path: '/',
      Component: Index,

    },
    {
      path: '/equipment',
      Component: EquipmentIndex,

    },
    {
      path: '/equipment/:id',
      Component: EquipmentDetail,

    },
    {
      path: '/packages',
      Component: PackagesIndex,

    },
    {
      path: '/book',
      Component: BookingForm,

    },
    {
      path: '/lookup',
      Component: Lookup,

    },
    {
      path: '/transport',
      Component: Transport,

    },
    {
      path: '/admin/login',
      Component: AdminLogin,

    },
    {
      path: '/admin',
      Component: AdminLayout,
      children: [
        { index: true, Component: AdminDashboard },
        { path: 'bookings', Component: AdminBookings },
        { path: 'equipment', Component: AdminEquipment },
        { path: 'packages', Component: AdminPackages },
        { path: 'offers', Component: AdminOffers },
        { path: 'transport', Component: AdminTransport },
        { path: 'settings', Component: AdminSettings },
        { path: 'team', Component: AdminTeam },
      ],
    },
  ])

  return <RouterProvider router={router} />
}
