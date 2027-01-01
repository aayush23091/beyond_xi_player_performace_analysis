import { getApiBaseUrl } from './env'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown
  constructor(status: number, detail: unknown, message?: string) {
    super(message ?? `API request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

export class NetworkError extends Error {
  readonly cause: unknown
  constructor(cause: unknown) {
    super(
      `Network failure: ${cause instanceof Error ? cause.message : String(cause)}`,
    )
    this.name = 'NetworkError'
    this.cause = cause
  }
}

export class TimeoutError extends Error {
  constructor() {
    super('Request timed out')
    this.name = 'TimeoutError'
  }
}

export interface ApiRequestOptions {
  timeoutMs?: number
  headers?: Record<string, string>
}

type RequestInput = ApiRequestOptions & {
  method?: string
  body?: unknown
}

function buildUrl(path: string): string {
  const base = getApiBaseUrl()
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${base}${normalizedPath}`
}

async function readJsonBody(response: Response): Promise<unknown> {
  const text = await response.text()
  if (text.trim() === '') {
    throw new Error('Unexpected response format: empty body')
  }
  try {
    return JSON.parse(text)
  } catch (cause) {
    throw new Error('Unexpected response format: invalid JSON', { cause })
  }
}

function isAbortError(error: unknown): boolean {
  return (
    error !== null &&
    typeof error === 'object' &&
    'name' in error &&
    (error as { name: string }).name === 'AbortError'
  )
}

export async function request<T>(
  path: string,
  input: RequestInput = {},
): Promise<T> {
  const { method = 'GET', body, headers, timeoutMs } = input
  const url = buildUrl(path)

  const controller = new AbortController()
  const timeoutId = timeoutMs
    ? setTimeout(() => controller.abort(), timeoutMs)
    : undefined

  try {
    const response = await fetch(url, {
      method,
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(headers ?? {}),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      signal: controller.signal,
    })

    if (timeoutId !== undefined) {
      clearTimeout(timeoutId)
    }

    if (response.status === 204) {
      return undefined as T
    }

    const contentType = response.headers.get('content-type') ?? ''
    const isJson = contentType.includes('application/json')

    if (!response.ok) {
      let detail: unknown = response.statusText
      if (isJson) {
        try {
          const parsed = (await readJsonBody(response)) as {
            detail?: unknown
          }
          detail = parsed.detail ?? response.statusText
        } catch {
          detail = response.statusText
        }
      }
      throw new ApiError(
        response.status,
        detail,
        `API error ${response.status}: ${String(detail)}`,
      )
    }

    if (!isJson) {
      throw new Error(
        `Unexpected response format: expected application/json, received ${contentType || 'none'}`,
      )
    }

    return (await readJsonBody(response)) as T
  } catch (error) {
    if (timeoutId !== undefined) {
      clearTimeout(timeoutId)
    }
    if (error instanceof ApiError) {
      throw error
    }
    if (isAbortError(error)) {
      throw new TimeoutError()
    }
    throw new NetworkError(error)
  }
}

export async function get<T>(
  path: string,
  options?: ApiRequestOptions,
): Promise<T> {
  return request<T>(path, { ...options, method: 'GET' })
}

export async function post<T>(
  path: string,
  body: unknown,
  options?: ApiRequestOptions,
): Promise<T> {
  return request<T>(path, { ...options, method: 'POST', body })
}
