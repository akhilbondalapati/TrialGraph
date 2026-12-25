/** Minimal typed fetch wrapper. All API errors share one envelope (see backend core/errors.py). */

export interface ApiErrorBody {
  error: { code: string; message: string; details?: unknown }
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

const BASE = import.meta.env.VITE_API_BASE_URL ?? ''

type Params = Record<string, string | number | boolean | string[] | undefined | null>

export function toQuery(params: Params): string {
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => qs.append(key, v))
    else qs.append(key, String(value))
  }
  const s = qs.toString()
  return s ? `?${s}` : ''
}

export async function apiGet<T>(path: string, params: Params = {}, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${BASE}${path}${toQuery(params)}`, { signal })
  if (!res.ok) {
    let body: ApiErrorBody | undefined
    try {
      body = (await res.json()) as ApiErrorBody
    } catch {
      /* non-JSON error */
    }
    throw new ApiError(res.status, body?.error.code ?? 'http_error', body?.error.message ?? res.statusText)
  }
  return (await res.json()) as T
}
