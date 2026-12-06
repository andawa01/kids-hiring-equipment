import axios, { AxiosInstance, AxiosError } from 'axios'

let csrfToken: string | null = null

export function getCsrfToken(): string | null {
  const match = document.cookie.match(/(?:^|;\s*)pp_csrf=([^;]+)/)
  if (!match) return null
  const value = match[1]
  return value ? decodeURIComponent(value) : null
}

export const api: AxiosInstance = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  if (config.method && !['get', 'head', 'options'].includes(config.method)) {
    const t = getCsrfToken()
    if (t) config.headers['X-CSRF-Token'] = t
  }
  return config
})

interface ErrorBody {
  code?: string
  detail?: string
  request_id?: string
  errors?: { field: string; message: string }[]
  shortages?: { equipment_id: number; date: string; available: number; requested: number }[]
}

api.interceptors.response.use(
  (res) => res,
  (err: AxiosError) => {
    const body = (err.response?.data ?? {}) as ErrorBody
    const apiError: {
      status: number
      code: string
      detail: string
      requestId?: string
      errors?: ErrorBody['errors']
      shortages?: ErrorBody['shortages']
    } = {
      status: err.response?.status ?? 0,
      code: body.code ?? 'network_error',
      detail: body.detail ?? err.message,
      requestId: body.request_id ?? err.response?.headers?.['x-request-id'],
      errors: body.errors,
      shortages: body.shortages,
    }
    return Promise.reject(apiError)
  }
)
