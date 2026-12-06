import { useQuery } from '@tanstack/react-query'
import axios from 'axios'

// Query keys for TanStack Query — keep them simple and serialisable.
// Usage: useQuery({ queryKey: ['equipment', { q, category, sort, limit, offset }], ... })

/** Public catalogue GET /equipment */
export function useEquipment(filters: {
  q?: string
  category?: string
  sort?: string
  limit?: number
  offset?: number
}) {
  return useQuery({
    queryKey: ['equipment', filters],
    queryFn: async () => {
      const resp = await axios.get('/api/v1/equipment', {
        params: filters,
        withCredentials: false,
      })
      return resp.data
    },
    staleTime: 60_000,
  })
}

/** Single equipment GET /equipment/:id */
export function useEquipmentDetail(id: number) {
  return useQuery({
    queryKey: ['equipment', id],
    queryFn: async () => {
      const resp = await axios.get(`/api/v1/equipment/${id}`, {
        withCredentials: false,
      })
      return resp.data
    },
    staleTime: 30_000,
  })
}

/** WhatsApp link GET /equipment/:id/whatsapp-link */
export function useEquipmentsWhatsappLink(id: number) {
  return useQuery({
    queryKey: ['equipment', id, 'whatsapp-link'],
    queryFn: async () => {
      const resp = await axios.get(`/api/v1/equipment/${id}/whatsapp-link`, {
        withCredentials: false,
      })
      return resp.data
    },
    staleTime: 30_000,
  })
}

/** Equipment categories GET /equipment/categories */
export function useEquipmentCategories() {
  return useQuery({
    queryKey: ['equipment', 'categories'],
    queryFn: async () => {
      const resp = await axios.get('/api/v1/equipment/categories', {
        withCredentials: false,
      })
      return resp.data as string[]
    },
    staleTime: 300_000,
  })
}

/** Package list GET /packages */
export function usePackages(filters: {
  age_category?: string
  q?: string
  sort?: string
  limit?: number
  offset?: number
}) {
  return useQuery({
    queryKey: ['packages', filters],
    queryFn: async () => {
      const resp = await axios.get('/api/v1/packages', {
        params: filters,
        withCredentials: false,
      })
      return resp.data
    },
    staleTime: 60_000,
  })
}

/** Single package GET /packages/:id */
export function usePackageDetail(id: number) {
  return useQuery({
    queryKey: ['package', id],
    queryFn: async () => {
      const resp = await axios.get(`/api/v1/packages/${id}`, {
        withCredentials: false,
      })
      return resp.data
    },
    staleTime: 30_000,
  })
}

/** Availability day-by-day GET /equipment/:id/availability */
export function useEquipmentAvailability(equipmentId: number, start?: string, end?: string) {
  return useQuery({
    queryKey: ['equipment', equipmentId, 'availability', start, end],
    queryFn: async () => {
      const resp = await axios.get(`/api/v1/equipment/${equipmentId}/availability`, {
        params: { start, end },
        withCredentials: false,
      })
      return resp.data
    },
    staleTime: 30_000,
  })
}

/** Batch availability GET /equipment/availability?equipment_ids=... */
export function useBatchAvailability(equipmentIds: number[], start?: string, end?: string) {
  return useQuery({
    queryKey: ['batch-availability', equipmentIds, start, end],
    queryFn: async () => {
      const resp = await axios.get('/api/v1/equipment/availability', {
        params: {
          equipment_ids: equipmentIds.join(','),
          start,
          end,
        },
        withCredentials: false,
      })
      return resp.data
    },
    staleTime: 60_000,
  })
}
