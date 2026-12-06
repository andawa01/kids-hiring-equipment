import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams, useNavigate, Link } from 'react-router-dom'
import { formatMoney } from '@/lib/money'
import { useEquipment } from '@/lib/queries'
import { useEquipmentCategories } from '@/lib/queries'

export default function EquipmentIndex() {
  const [searchParams] = useSearchParams()
  const q = searchParams.get('q') || ''
  const category = searchParams.get('category') || ''
  const sort = searchParams.get('sort') || 'default'
  const limit = Number(searchParams.get('limit')) || 50
  const offset = Number(searchParams.get('offset')) || 0

  const { data: categoriesData } = useEquipmentCategories()
  const categories = Array.isArray(categoriesData) ? categoriesData : ['kids', 'teenagers', 'youths', 'adults', 'elderly']

  const { data, isLoading, isError } = useEquipment({ q, category, sort, limit, offset })

  if (isLoading) return <div className="text-center py-8">Loading equipment catalogue…</div>
  if (isError) return <div className="text-center py-8 text-red-500">Failed to load equipment.</div>

  const items = data?.items || []
  const total = data?.total || 0

  const updateParam = (key: string, value: string) => {
    const url = new URL(window.location.href)
    if (value === '') url.searchParams.delete(key)
    else url.searchParams.set(key, value)
    window.history.pushState({}, '', url)
  }

  return (
    <div className="container mx-auto px-4 py-8">
      <h1 className="text-3xl font-bold mb-6">Equipment Catalogue</h1>

      {/* Filter row */}
      <div className="mb-4 flex flex-col sm:flex-row gap-2 sm:gap-3">
        {/* Search */}
        <div className="flex-1">
          <input
            type="text"
            placeholder="Search equipment…"
            value={q}
            onChange={e => updateParam('q', e.target.value)}
            className="w-full px-4 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>

        {/* Category filter */}
        <div className="flex-0">
          <select
            value={category}
            onChange={e => updateParam('category', e.target.value)}
            className="px-3 py-2 border rounded-md"
          >
            <option value="">All categories</option>
            {categories.map((c: string) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>

        {/* Sort */}
        <select
          value={sort}
          onChange={e => updateParam('sort', e.target.value)}
          className="px-3 py-2 border rounded-md"
        >
          <option value="default">Default</option>
          <option value="name">Name</option>
          <option value="price_asc">Price low → high</option>
          <option value="price_desc">Price high → low</option>
          <option value="newest">Newest</option>
        </select>
      </div>

      {/* Equipment grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mt-6">
        {items.map((eq: any) => (
          <div key={eq.id} className="border rounded-lg overflow-hidden shadow-sm hover:shadow-md transition-shadow">
            <img
              src={eq.image_url || '/placeholder-equipment.jpg'}
              alt={eq.name}
              className="h-48 w-full object-cover"
            />
            <div className="p-4">
              <Link to={`/equipment/${eq.id}`} className="text-lg font-semibold hover:text-blue-600">
                {eq.name}
              </Link>
              <p className="text-sm text-gray-500 mt-1">{eq.description?.substring(0, 80)}…</p>
              <p className="mt-2 font-medium text-blue-600">{formatMoney(eq.price_per_day)} / day</p>
              <Link
                to={`/book?equipment_id=${eq.id}`}
                className="mt-3 inline-block rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
              >
                Book now
              </Link>
            </div>
          </div>
        ))}
      </div>

      {/* Pagination */}
      {total > limit && (
        <div className="mt-8 flex justify-between items-center">
          <p className="text-sm text-gray-600">
            Showing {offset + 1}-{Math.min(offset + limit, total)} of {total} items
          </p>
          <div className="flex gap-2">
            {offset > 0 && (
              <button
                onClick={() => updateParam('offset', String(Math.max(0, offset - limit)))}
                className="px-4 py-2 border rounded-md hover:bg-gray-50"
              >
                Prev
              </button>
            )}
            {offset + limit < total && (
              <button
                onClick={() => updateParam('offset', String(offset + limit))}
                className="px-4 py-2 border rounded-md hover:bg-gray-50"
              >
                Next
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
