// TanStack Query hooks for the admin API. Every admin query key starts with
// 'admin' so a single invalidateAdmin() refresh covers lists and detail views.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import type { ApiError } from './errors'
import type {
  AdminUser,
  AuditOut,
  BlackoutOut,
  BookingAdminOut,
  BookingListItem,
  BookingStatus,
  DashboardOut,
  EquipmentOut,
  IntegrityOut,
  OfferOut,
  PackageOut,
  Page,
  PaymentMethod,
  SettingsMap,
  TokenOut,
  TransportOut,
} from './adminTypes'

function useInvalidateAdmin() {
  const qc = useQueryClient()
  return () => {
    qc.invalidateQueries({ queryKey: ['admin'] })
    qc.invalidateQueries({ queryKey: ['me'] })
  }
}

// ------------------------------------------------------------------ queries
export function useMe() {
  return useQuery<AdminUser>({
    queryKey: ['me'],
    queryFn: async () => (await api.get('/auth/me')).data,
    retry: false,
    staleTime: 60_000,
  })
}

export function useDashboard() {
  return useQuery<DashboardOut>({
    queryKey: ['admin', 'dashboard'],
    queryFn: async () => (await api.get('/admin/dashboard')).data,
  })
}

export interface BookingFilters {
  status?: BookingStatus | ''
  start?: string
  end?: string
  q?: string
  sort?: 'created_desc' | 'created_asc' | 'start_asc' | 'start_desc'
  limit?: number
  offset?: number
}

export function useAdminBookings(filters: BookingFilters) {
  return useQuery<Page<BookingListItem>>({
    queryKey: ['admin', 'bookings', filters],
    queryFn: async () => (await api.get('/admin/bookings', { params: filters })).data,
    placeholderData: (prev) => prev,
  })
}

export function useAdminBooking(id: number | null) {
  return useQuery<BookingAdminOut>({
    queryKey: ['admin', 'booking', id],
    queryFn: async () => (await api.get(`/admin/bookings/${id}`)).data,
    enabled: id != null,
  })
}

export interface EquipmentFilters {
  q?: string
  category?: string
  active?: boolean | ''
  sort?: 'default' | 'price_asc' | 'price_desc' | 'name' | 'newest'
  limit?: number
  offset?: number
}

export function useAdminEquipment(filters: EquipmentFilters) {
  return useQuery<Page<EquipmentOut>>({
    queryKey: ['admin', 'equipment', filters],
    queryFn: async () => (await api.get('/admin/equipment', { params: filters })).data,
    placeholderData: (prev) => prev,
  })
}

export function useAllEquipment() {
  return useQuery<Page<EquipmentOut>>({
    queryKey: ['admin', 'equipment', 'all-for-package'],
    queryFn: async () => (await api.get('/admin/equipment', { params: { limit: 200 } })).data,
    staleTime: 120_000,
  })
}

export interface PackageFilters {
  q?: string
  age_category?: string
  active?: boolean | ''
  sort?: 'default' | 'price_asc' | 'price_desc' | 'name' | 'newest'
  limit?: number
  offset?: number
}

export function useAdminPackages(filters: PackageFilters) {
  return useQuery<Page<PackageOut>>({
    queryKey: ['admin', 'packages', filters],
    queryFn: async () => (await api.get('/admin/packages', { params: filters })).data,
    placeholderData: (prev) => prev,
  })
}

export function useAdminOffers(filters: { active?: boolean | ''; limit?: number; offset?: number }) {
  return useQuery<Page<OfferOut>>({
    queryKey: ['admin', 'offers', filters],
    queryFn: async () => (await api.get('/admin/offers', { params: filters })).data,
    placeholderData: (prev) => prev,
  })
}

export function useAdminTransport(filters: { kind?: string; active?: boolean | ''; limit?: number; offset?: number }) {
  return useQuery<Page<TransportOut>>({
    queryKey: ['admin', 'transport', filters],
    queryFn: async () => (await api.get('/admin/transport', { params: filters })).data,
    placeholderData: (prev) => prev,
  })
}

export function useAdminSettings() {
  return useQuery<SettingsMap>({
    queryKey: ['admin', 'settings'],
    queryFn: async () => (await api.get('/admin/settings')).data,
  })
}

export function useBlackouts() {
  return useQuery<Page<BlackoutOut>>({
    queryKey: ['admin', 'blackouts'],
    queryFn: async () => (await api.get('/admin/blackout-dates', { params: { limit: 200 } })).data,
  })
}

export function useIntegrity() {
  return useQuery<IntegrityOut>({
    queryKey: ['admin', 'integrity'],
    queryFn: async () => (await api.get('/admin/system/integrity')).data,
  })
}

export function useAuditLog(limit = 25) {
  return useQuery<Page<AuditOut>>({
    queryKey: ['admin', 'audit', limit],
    queryFn: async () => (await api.get('/admin/audit-log', { params: { limit } })).data,
  })
}

export function useTeam() {
  return useQuery<Page<AdminUser>>({
    queryKey: ['admin', 'team'],
    queryFn: async () => (await api.get('/admin/admins', { params: { limit: 200 } })).data,
  })
}

// ------------------------------------------------------------------ auth
export function useLogin() {
  const qc = useQueryClient()
  return useMutation<TokenOut, ApiError, { email: string; password: string; otp?: string }>({
    mutationFn: async (body) => (await api.post('/auth/login', body)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['me'] }),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation<void, ApiError, void>({
    mutationFn: async () => {
      await api.post('/auth/logout')
    },
    onSettled: () => qc.clear(),
  })
}

// ------------------------------------------------------------------ bookings
export type DecisionAction = 'approve' | 'reject' | 'cancel' | 'complete'

export function useDecision() {
  const invalidate = useInvalidateAdmin()
  return useMutation<
    BookingAdminOut,
    ApiError,
    { id: number; action: DecisionAction; note?: string; override?: boolean }
  >({
    mutationFn: async ({ id, action, ...body }) =>
      (await api.post(`/admin/bookings/${id}/${action}`, body)).data,
    onSuccess: invalidate,
  })
}

export function usePayOnDelivery() {
  const invalidate = useInvalidateAdmin()
  return useMutation<
    BookingAdminOut,
    ApiError,
    { id: number; amount?: number; method?: PaymentMethod; reference?: string; note?: string }
  >({
    mutationFn: async ({ id, ...body }) =>
      (await api.post(`/admin/bookings/${id}/payments/pay-on-delivery`, body)).data,
    onSuccess: invalidate,
  })
}

export function useAddPayment() {
  const invalidate = useInvalidateAdmin()
  return useMutation<
    BookingAdminOut,
    ApiError,
    { id: number; amount: number; method: PaymentMethod; reference?: string; note?: string }
  >({
    mutationFn: async ({ id, ...body }) => (await api.post(`/admin/bookings/${id}/payments`, body)).data,
    onSuccess: invalidate,
  })
}

export function useRefundPayment() {
  const invalidate = useInvalidateAdmin()
  return useMutation<
    BookingAdminOut,
    ApiError,
    { id: number; paymentId: number; amount?: number; reason?: string }
  >({
    mutationFn: async ({ id, paymentId, ...body }) =>
      (await api.post(`/admin/bookings/${id}/payments/${paymentId}/refund`, body)).data,
    onSuccess: invalidate,
  })
}

export function useVoidPayment() {
  const invalidate = useInvalidateAdmin()
  return useMutation<BookingAdminOut, ApiError, { id: number; paymentId: number; reason?: string }>({
    mutationFn: async ({ id, paymentId, ...body }) =>
      (await api.post(`/admin/bookings/${id}/payments/${paymentId}/void`, body)).data,
    onSuccess: invalidate,
  })
}

export function useMpesaPrompt() {
  const invalidate = useInvalidateAdmin()
  return useMutation<
    { payment_id: number; status: string; message: string },
    ApiError,
    { id: number; amount?: number; phone?: string }
  >({
    mutationFn: async ({ id, ...body }) => (await api.post(`/admin/bookings/${id}/payments/mpesa`, body)).data,
    onSuccess: invalidate,
  })
}

// ------------------------------------------------------------------ generic CRUD
export function useSaveResource<TBody>(path: string) {
  const invalidate = useInvalidateAdmin()
  return useMutation<unknown, ApiError, { id?: number; body: TBody }>({
    mutationFn: async ({ id, body }) =>
      id != null ? (await api.patch(`${path}/${id}`, body)).data : (await api.post(path, body)).data,
    onSuccess: invalidate,
  })
}

export function useDeleteResource(path: string) {
  const invalidate = useInvalidateAdmin()
  return useMutation<unknown, ApiError, number>({
    mutationFn: async (id) => (await api.delete(`${path}/${id}`)).data,
    onSuccess: invalidate,
  })
}

export const useSaveEquipment = () => useSaveResource<Record<string, unknown>>('/admin/equipment')
export const useDeleteEquipment = () => useDeleteResource('/admin/equipment')
export const useSavePackage = () => useSaveResource<Record<string, unknown>>('/admin/packages')
export const useDeletePackage = () => useDeleteResource('/admin/packages')
export const useSaveOffer = () => useSaveResource<Record<string, unknown>>('/admin/offers')
export const useDeleteOffer = () => useDeleteResource('/admin/offers')
export const useSaveTransport = () => useSaveResource<Record<string, unknown>>('/admin/transport')
export const useDeleteTransport = () => useDeleteResource('/admin/transport')
export const useSaveAdmin = () => useSaveResource<Record<string, unknown>>('/admin/admins')

export function useSaveSettings() {
  const invalidate = useInvalidateAdmin()
  return useMutation<SettingsMap, ApiError, SettingsMap>({
    mutationFn: async (body) => (await api.patch('/admin/settings', body)).data,
    onSuccess: invalidate,
  })
}

export function useAddBlackout() {
  const invalidate = useInvalidateAdmin()
  return useMutation<BlackoutOut, ApiError, { start_date: string; end_date: string }>({
    mutationFn: async (body) => (await api.post('/admin/blackout-dates', body)).data,
    onSuccess: invalidate,
  })
}

export function useDeleteBlackout() {
  const invalidate = useInvalidateAdmin()
  return useMutation<unknown, ApiError, number>({
    mutationFn: async (id) => (await api.delete(`/admin/blackout-dates/${id}`)).data,
    onSuccess: invalidate,
  })
}
