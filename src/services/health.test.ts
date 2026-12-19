import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'

vi.mock('../lib/apiClient', () => ({
  get: vi.fn(),
}))

import { checkHealth } from './health'
import { get } from '../lib/apiClient'

const mockedGet = vi.mocked(get)

beforeEach(() => {
  mockedGet.mockReset()
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('checkHealth', () => {
  it('calls GET /health and returns the parsed response', async () => {
    const healthResponse = { status: 'ok' }
    mockedGet.mockResolvedValue(healthResponse)

    const result = await checkHealth()

    expect(mockedGet).toHaveBeenCalledTimes(1)
    expect(mockedGet).toHaveBeenCalledWith('/health')
    expect(result).toEqual(healthResponse)
  })
})
