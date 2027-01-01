import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'

vi.mock('./env', () => ({
  getApiBaseUrl: () => 'http://127.0.0.1:8000/api/v1',
}))

import { get, post } from './apiClient'

const baseUrl = 'http://127.0.0.1:8000/api/v1'

let fetchMock: ReturnType<typeof vi.fn>

beforeEach(() => {
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('request URL construction', () => {
  it('GET builds the full API URL from the configured base URL', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }),
    )

    await get<{ ok: boolean }>('/health')

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url] = fetchMock.mock.calls[0]
    expect(String(url)).toBe(`${baseUrl}/health`)
  })

  it('POST sends a JSON body and sets the content-type header', async () => {
    const payload = { player_id: 'p1', format: 'odi' }
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ created: true }), {
        status: 201,
        headers: { 'content-type': 'application/json' },
      }),
    )

    await post<{ created: boolean }>('/predictions', payload)

    const [, init] = fetchMock.mock.calls[0]
    expect(init.method).toBe('POST')
    expect(init.body).toBe(JSON.stringify(payload))
    expect(init.headers).toMatchObject({
      'Content-Type': 'application/json',
    })
  })
})

describe('successful JSON responses', () => {
  it('GET parses and returns a JSON response body', async () => {
    const data = { status: 'ok' }
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(data), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }),
    )

    const result = await get<{ status: string }>('/health')
    expect(result).toEqual(data)
  })

  it('POST parses and returns a JSON response body', async () => {
    const data = { prediction_id: 'abc', predicted_runs: 34.6 }
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(data), {
        status: 201,
        headers: { 'content-type': 'application/json' },
      }),
    )

    const result = await post<{ prediction_id: string; predicted_runs: number }>(
      '/predictions',
      { player_id: 'p1', format: 'odi' },
    )
    expect(result).toEqual(data)
  })
})

describe('FastAPI error responses (detail field)', () => {
  it('throws ApiError carrying status and detail from JSON error body', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'Player not found' }), {
        status: 404,
        headers: { 'content-type': 'application/json' },
      }),
    )

    await expect(get('/players/missing')).rejects.toMatchObject({
      status: 404,
      detail: 'Player not found',
      name: 'ApiError',
    })
  })

  it('throws ApiError with statusText when detail is absent', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({}), {
        status: 503,
        headers: { 'content-type': 'application/json' },
      }),
    )

    await expect(get('/players')).rejects.toMatchObject({
      status: 503,
      name: 'ApiError',
    })
  })
})

describe('network failures', () => {
  it('throws NetworkError when fetch rejects', async () => {
    fetchMock.mockRejectedValueOnce(
      new TypeError('connect ECONNREFUSED 127.0.0.1:8000'),
    )

    await expect(get('/health')).rejects.toMatchObject({
      name: 'NetworkError',
    })
  })

  it('throws TimeoutError when the request exceeds timeoutMs', async () => {
    fetchMock.mockImplementation((_url, init) => {
      return new Promise((_resolve, reject) => {
        const signal = (init as { signal?: AbortSignal } | undefined)?.signal
        const onAbort = () => {
          const error = new Error('The operation was aborted.')
          error.name = 'AbortError'
          reject(error)
        }
        if (signal?.aborted) {
          onAbort()
          return
        }
        signal?.addEventListener('abort', onAbort, { once: true })
      })
    })

    await expect(get('/health', { timeoutMs: 50 })).rejects.toMatchObject({
      name: 'TimeoutError',
    })
  })
})

describe('unexpected response formats', () => {
  it('returns undefined for a successful 204 response', async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }))

    await expect(post('/auth/change-password', {})).resolves.toBeUndefined()
  })

  it('throws when the response is not JSON', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response('not json', {
        status: 200,
        headers: { 'content-type': 'text/plain' },
      }),
    )

    await expect(get('/health')).rejects.toThrow(/Unexpected response format/)
  })

  it('throws when the response body is empty', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response('', {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }),
    )

    await expect(get('/health')).rejects.toThrow(/empty body/)
  })
})
