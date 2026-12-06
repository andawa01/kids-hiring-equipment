import React, { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { formatMoney } from '@/lib/money'
import { useEquipmentDetail, useEquipmentsWhatsappLink, useEquipmentAvailability } from '@/lib/queries'
import { formatISODate, parseISODate } from '@/lib/dates'

export default function EquipmentDetail() {
  const { id } = useParams<{ id: string }>()
  const equipmentId = Number(id)
  const [start, setStart] = useState<string>(formatISODate(new Date()))
  const [end, setEnd] = useState<string>(() => {
    const d = new Date()
    d.setDate(d.getDate() + 60)
    return formatISODate(d)
  })

  const { data: equipment, isLoading: eqLoading } = useEquipmentDetail(equipmentId)
  const { data: whatsapp } = useEquipmentsWhatsappLink(equipmentId)
  const { data: availability } = useEquipmentAvailability(equipmentId, start, end)

  if (eqLoading) return <div className="text-center py-8">Loading equipment…</div>
  if (!equipment) return <div className="text-center py-8 text-red-500">Equipment not found.</div>

  return (
    <div className="container mx-auto px-4 py-8">
      <Link to="/equipment" className="text-blue-600 hover:underline mb-4 inline-block">
        ← Back to catalogue
      </Link>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Left column: image + details */}
        <div>
          <img
            src={equipment.image_url || '/placeholder-equipment.jpg'}
            alt={equipment.name}
            className="w-full h-64 object-cover rounded-lg"
          />
          <h1 className="text-3xl font-bold mt-4">{equipment.name}</h1>
          <p className="text-gray-600 mt-2">{equipment.description}</p>
          <p className="mt-4 text-2xl font-bold text-blue-600">{formatMoney(equipment.price_per_day)} / day</p>
          <p className="mt-1 text-sm text-gray-500">Category: {equipment.category}</p>
          <p className="text-sm text-gray-500">Stock: {equipment.total_units} units</p>

          <Link
            to={`/book?equipment_id=${equipment.id}`}
            className="inline-block mt-4 mr-2 px-5 py-2 bg-indigo-600 text-white rounded-md font-medium hover:bg-indigo-700"
          >
            Book this equipment
          </Link>

          {/* WhatsApp chat button — only when a number is configured */}
          {whatsapp?.whatsapp_link && (
            <a
              href={whatsapp.whatsapp_link}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-block mt-4 px-4 py-2 bg-green-500 text-white rounded-md hover:bg-green-600"
            >
              💬 Chat on WhatsApp
            </a>
          )}
        </div>

        {/* Right column: availability calendar */}
        <div>
          <h2 className="text-xl font-bold mb-4">Availability calendar</h2>
          <div className="flex gap-2 mb-4">
            <input
              type="date"
              value={start}
              onChange={e => setStart(e.target.value)}
              className="px-3 py-2 border rounded-md"
            />
            <input
              type="date"
              value={end}
              onChange={e => setEnd(e.target.value)}
              className="px-3 py-2 border rounded-md"
            />
          </div>

          {availability?.days && (
            <div className="grid grid-cols-7 gap-1">
              {availability.days.map((day: any) => (
                <div
                  key={day.date}
                  className={`p-2 text-center text-xs rounded ${
                    day.available_units === 0
                      ? 'bg-red-100 text-red-600'
                      : day.available_units < day.total_units
                      ? 'bg-yellow-100 text-yellow-800'
                      : 'bg-green-100 text-green-800'
                  }`}
                  title={`${day.available_units} of ${day.total_units} available`}
                >
                  <div>{new Date(day.date).getDate()}</div>
                  <div className="font-bold">{day.available_units}</div>
                </div>
              ))}
            </div>
          )}
          {availability?.min_available !== undefined && (
            <p className="mt-4 text-sm text-gray-600">
              Max bookable units in this range: <strong>{availability.min_available}</strong>
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
