import React from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { formatMoney } from '@/lib/money'
import { useEquipment, usePackages } from '@/lib/queries'

export default function Home() {
  const { data: equipmentData } = useEquipment({ limit: 6, offset: 0, sort: 'newest' })
  const { data: kidsPackages } = usePackages({ age_category: 'kids', limit: 4, offset: 0 })
  const { data: teenPackages } = usePackages({ age_category: 'teenagers', limit: 4, offset: 0 })
  const { data: youthPackages } = usePackages({ age_category: 'youths', limit: 4, offset: 0 })

  const featuredEquipment = equipmentData?.items || []
  const kids = kidsPackages?.items || []
  const teens = teenPackages?.items || []
  const youths = youthPackages?.items || []

  return (
    <div>
      {/* Hero */}
      <section className="bg-gradient-to-r from-blue-600 to-blue-800 text-white py-20 px-4">
        <div className="container mx-auto text-center">
          <h1 className="text-4xl md:text-6xl font-bold mb-4">PartyPlay Equipment Hire</h1>
          <p className="text-xl md:text-2xl mb-8 max-w-2xl mx-auto">
            Making every party unforgettable with quality play equipment for kids, teens, and adults.
          </p>
          <div className="flex gap-4 justify-center">
            <Link
              to="/equipment"
              className="px-6 py-3 bg-white text-blue-600 rounded-md font-semibold hover:bg-gray-100"
            >
              Browse Equipment
            </Link>
            <Link
              to="/packages"
              className="px-6 py-3 border-2 border-white text-white rounded-md font-semibold hover:bg-white hover:text-blue-600"
            >
              View Packages
            </Link>
          </div>
        </div>
      </section>

      {/* Featured equipment */}
      <section className="container mx-auto px-4 py-12">
        <h2 className="text-2xl font-bold mb-6">Featured Equipment</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {featuredEquipment.map((eq: any) => (
            <div key={eq.id} className="border rounded-lg overflow-hidden shadow-sm hover:shadow-md transition-shadow">
              <img
                src={eq.image_url || '/placeholder-equipment.jpg'}
                alt={eq.name}
                className="h-48 w-full object-cover"
              />
              <div className="p-4">
                <h3 className="text-lg font-semibold">{eq.name}</h3>
                <p className="text-sm text-gray-500 mt-1">{eq.description?.substring(0, 80)}…</p>
                <p className="mt-2 font-medium text-blue-600">{formatMoney(eq.price_per_day)} / day</p>
                <Link
                  to={`/equipment/${eq.id}`}
                  className="mt-2 inline-block text-sm text-blue-600 hover:underline"
                >
                  View details →
                </Link>
              </div>
            </div>
          ))}
        </div>
        <div className="text-center mt-6">
          <Link to="/equipment" className="text-blue-600 hover:underline">
            See all equipment →
          </Link>
        </div>
      </section>

      {/* Packages by age tier */}
      <section className="container mx-auto px-4 py-12">
        <h2 className="text-2xl font-bold mb-6">Packages by Age Group</h2>

        {kids.length > 0 && (
          <div className="mb-8">
            <h3 className="text-xl font-semibold mb-4">Kids</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {kids.map((pkg: any) => (
                <div key={pkg.id} className="border rounded-lg p-4 hover:shadow-md transition-shadow">
                  <h4 className="font-semibold">{pkg.name}</h4>
                  <p className="text-sm text-gray-500 mt-1">{pkg.description?.substring(0, 60)}…</p>
                  <p className="mt-2 font-medium text-blue-600">{formatMoney(pkg.price)}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {teens.length > 0 && (
          <div className="mb-8">
            <h3 className="text-xl font-semibold mb-4">Teenagers</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {teens.map((pkg: any) => (
                <div key={pkg.id} className="border rounded-lg p-4 hover:shadow-md transition-shadow">
                  <h4 className="font-semibold">{pkg.name}</h4>
                  <p className="text-sm text-gray-500 mt-1">{pkg.description?.substring(0, 60)}…</p>
                  <p className="mt-2 font-medium text-blue-600">{formatMoney(pkg.price)}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {youths.length > 0 && (
          <div className="mb-8">
            <h3 className="text-xl font-semibold mb-4">Youths</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {youths.map((pkg: any) => (
                <div key={pkg.id} className="border rounded-lg p-4 hover:shadow-md transition-shadow">
                  <h4 className="font-semibold">{pkg.name}</h4>
                  <p className="text-sm text-gray-500 mt-1">{pkg.description?.substring(0, 60)}…</p>
                  <p className="mt-2 font-medium text-blue-600">{formatMoney(pkg.price)}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="text-center mt-6">
          <Link to="/packages" className="text-blue-600 hover:underline">
            See all packages →
          </Link>
        </div>
      </section>
    </div>
  )
}
