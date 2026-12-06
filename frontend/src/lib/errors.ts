// Backend errors always look like { detail, code, request_id }.
// Branch on `code`, never on `detail`. Always surface `request_id` to support.

export interface ApiError {
  status: number
  code: string
  detail: string
  requestId?: string
  errors?: { field: string; message: string }[]
  shortages?: { equipment_id: number; date: string; available: number; requested: number }[]
}

export function isApiError(err: unknown): err is ApiError {
  return typeof err === 'object' && err !== null && 'code' in err && 'detail' in err
}

export function userMessage(err: unknown): string {
  if (!isApiError(err)) return 'Something went wrong. Please try again.'
  return err.detail || 'Something went wrong. Please try again.'
}
