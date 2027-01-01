import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./env', () => ({
  getApiBaseUrl: () => 'http://127.0.0.1:8000/api/v1',
}))

import {
  changePassword,
  getCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
  updateProfile,
} from './auth'

const baseUrl = 'http://127.0.0.1:8000/api/v1'

let fetchMock: ReturnType<typeof vi.fn>

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })
}

beforeEach(() => {
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('auth API service', () => {
  it('registers with the exact public payload and returns the public user', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        id: 'user-1',
        full_name: 'Aayush Sharma',
        email: 'aayush@example.com',
        role: 'user',
        created_at: null,
      }),
    )

    const user = await registerUser({
      full_name: 'Aayush Sharma',
      email: 'aayush@example.com',
      password: 'StrongPass1!',
      confirm_password: 'StrongPass1!',
    })

    expect(user).toEqual({
      id: 'user-1',
      full_name: 'Aayush Sharma',
      email: 'aayush@example.com',
      role: 'user',
      created_at: null,
    })

    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toBe(`${baseUrl}/auth/register`)
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body as string)).toEqual({
      full_name: 'Aayush Sharma',
      email: 'aayush@example.com',
      password: 'StrongPass1!',
      confirm_password: 'StrongPass1!',
    })
    expect(JSON.parse(init.body as string)).not.toHaveProperty('role')
  })

  it('logs in and returns the token contract', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        access_token: 'token-123',
        token_type: 'bearer',
        expires_in: 1800,
      }),
    )

    const token = await loginUser({
      email: 'aayush@example.com',
      password: 'StrongPass1!',
    })

    expect(token).toEqual({
      access_token: 'token-123',
      token_type: 'bearer',
      expires_in: 1800,
    })
    expect(String(fetchMock.mock.calls[0][0])).toBe(`${baseUrl}/auth/login`)
  })

  it('fetches the current user with a bearer token', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        id: 'user-1',
        full_name: 'Aayush Sharma',
        email: 'aayush@example.com',
        role: 'user',
        created_at: '2026-12-30T00:00:00Z',
      }),
    )

    const user = await getCurrentUser('token-123')

    expect(user.email).toBe('aayush@example.com')
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toBe(`${baseUrl}/auth/me`)
    expect(init.headers).toMatchObject({ Authorization: 'Bearer token-123' })
  })

  it('strips password hashes if a server response leaks them', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        id: 'user-1',
        full_name: 'Aayush Sharma',
        email: 'aayush@example.com',
        role: 'user',
        created_at: null,
        password_hash: 'should-not-leak',
      }),
    )

    const user = await getCurrentUser('token-123')

    expect(user).not.toHaveProperty('password_hash')
    expect(user).toEqual({
      id: 'user-1',
      full_name: 'Aayush Sharma',
      email: 'aayush@example.com',
      role: 'user',
      created_at: null,
    })
  })

  it('updates the profile with the exact PATCH payload and returns the public user', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        id: 'user-1',
        full_name: 'New Name',
        email: 'aayush@example.com',
        role: 'user',
        created_at: '2026-12-30T00:00:00Z',
      }),
    )

    const user = await updateProfile('token-123', { full_name: 'New Name' })

    expect(user).toEqual({
      id: 'user-1',
      full_name: 'New Name',
      email: 'aayush@example.com',
      role: 'user',
      created_at: '2026-12-30T00:00:00Z',
    })
    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toBe(`${baseUrl}/users/me`)
    expect(init.method).toBe('PATCH')
    expect(init.headers).toMatchObject({ Authorization: 'Bearer token-123' })
    expect(JSON.parse(init.body as string)).toEqual({ full_name: 'New Name' })
  })

  it('changes the password with the exact request schema and accepts 204', async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }))

    await expect(
      changePassword('token-123', {
        current_password: 'OldPass1!',
        new_password: 'NewPass1!',
        confirm_password: 'NewPass1!',
      }),
    ).resolves.toBeUndefined()

    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toBe(`${baseUrl}/auth/change-password`)
    expect(init.method).toBe('POST')
    expect(init.headers).toMatchObject({ Authorization: 'Bearer token-123' })
    expect(JSON.parse(init.body as string)).toEqual({
      current_password: 'OldPass1!',
      new_password: 'NewPass1!',
      confirm_password: 'NewPass1!',
    })
  })

  it('rejects malformed update profile payloads instead of guessing', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        id: 'user-1',
        full_name: 'Aayush Sharma',
        email: 'aayush@example.com',
        role: 'superuser',
        created_at: null,
      }),
    )

    await expect(updateProfile('token-123', { full_name: 'Name' })).rejects.toThrow(
      'Unexpected response format: invalid user payload',
    )
  })

  it('logs out with a bodyless POST', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ message: 'logged out' }))

    await expect(logoutUser()).resolves.toEqual({ message: 'logged out' })

    const [url, init] = fetchMock.mock.calls[0]
    expect(String(url)).toBe(`${baseUrl}/auth/logout`)
    expect(init.method).toBe('POST')
    expect(init.body).toBeUndefined()
  })

  it('rejects malformed auth payloads instead of guessing', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ access_token: '' }))

    await expect(loginUser({ email: 'a@example.com', password: 'x' })).rejects.toThrow(
      'Unexpected response format: invalid token payload',
    )
  })

  it('propagates backend status codes', async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: 'Email already registered' }, 409),
    )

    await expect(
      registerUser({
        full_name: 'Aayush',
        email: 'a@example.com',
        password: 'StrongPass1!',
        confirm_password: 'StrongPass1!',
      }),
    ).rejects.toMatchObject({
      name: 'ApiError',
      status: 409,
      detail: 'Email already registered',
    })
  })
})