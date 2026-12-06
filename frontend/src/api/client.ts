import axios, { AxiosInstance, AxiosError, AxiosResponse } from 'axios'

// ----------------------------------------------------------------
// Simple in-memory ETag cache for public catalogue GETs.
// Backend sends ETag + Cache-Control on public catalogue endpoints.
// ----------------------------------------------------------------
const etagCache = new Map<string, { etag: string; data: unknown }>()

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

// ----------------------------------------------------------------
// Request interceptor: CSRF + ETag
// ----------------------------------------------------------------
api.interceptors.request.use((config) => {
  if (config.method && !['get', 'head', 'options'].includes(config.method)) {
    const t = getCsrfToken()
    if (t) config.headers['X-CSRF-Token'] = t
  }
  // ETag: send If-None-Match for cached public GETs
  if (config.method === 'get') {
    const url = config.url ?? ''
    const cached = etagCache.get(url)
    if (cached) {
      config.headers['If-None-Match'] = cached.etag
    }
  }
  return config
})

// ----------------------------------------------------------------
// Response interceptor: cache ETag, handle 304
// ----------------------------------------------------------------
api.interceptors.response.use(
  (res: AxiosResponse) => {
    // Cache ETag for future requests
    const etag = res.headers['etag']
    const url = res.config?.url
    if (etag && url) {
      etagCache.set(url, { etag, data: res.data })
    }
    return res
  },
  (err: AxiosError) => {
    // Handle 304 Not Modified — return cached data
    const url = err.config?.url
    if (err.response?.status === 304 && url) {
      const cached = etagCache.get(url)
      if (cached) {
        return Promise.resolve({
          ...err.response,
          status: 200,
          data: cached.data,
        } as AxiosResponse)
      }
    }
    const body = (err.response?.data ?? {}) as {
      code?: string
      detail?: string
      request_id?: string
      errors?: { field: string; message: string }[]
      shortages?: { equipment_id: number; date: string; available: number; requested: number }[]
    }
    const apiError = {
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
