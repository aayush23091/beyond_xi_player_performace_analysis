import { describe, expect, it } from 'vitest'
import { getApiBaseUrl } from './env'

describe('getApiBaseUrl', () => {
  it('returns the configured API base URL without a trailing slash', () => {
    expect(getApiBaseUrl()).toBe('http://127.0.0.1:8000/api/v1')
  })
})
