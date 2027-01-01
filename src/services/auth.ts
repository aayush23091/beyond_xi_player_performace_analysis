import { get, post, request } from '../lib/apiClient'
import type {
  ChangePasswordRequest,
  LoginRequest,
  RegisterRequest,
  TokenResponse,
  UpdateProfileRequest,
  UserResponse,
} from '../types/api'

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function parseUserResponse(value: unknown): UserResponse {
  if (!isRecord(value)) {
    throw new Error('Unexpected response format: invalid user payload')
  }

  const { id, full_name, email, role, created_at } = value

  if (typeof id !== 'string') {
    throw new Error('Unexpected response format: invalid user payload')
  }
  if (typeof full_name !== 'string') {
    throw new Error('Unexpected response format: invalid user payload')
  }
  if (typeof email !== 'string') {
    throw new Error('Unexpected response format: invalid user payload')
  }
  if (role !== 'user' && role !== 'admin') {
    throw new Error('Unexpected response format: invalid user payload')
  }
  if (created_at !== null && typeof created_at !== 'string') {
    throw new Error('Unexpected response format: invalid user payload')
  }

  // Whitelist the public fields so a future server response cannot leak
  // password hashes or other secrets into client state.
  return { id, full_name, email, role, created_at }
}

function parseTokenResponse(value: unknown): TokenResponse {
  if (!isRecord(value)) {
    throw new Error('Unexpected response format: invalid token payload')
  }

  const { access_token, token_type, expires_in } = value

  if (
    typeof access_token !== 'string' ||
    access_token.length === 0 ||
    typeof token_type !== 'string' ||
    typeof expires_in !== 'number' ||
    !Number.isFinite(expires_in)
  ) {
    throw new Error('Unexpected response format: invalid token payload')
  }

  return { access_token, token_type, expires_in }
}

export async function registerUser(
  payload: RegisterRequest,
): Promise<UserResponse> {
  const response = await post<unknown>('/auth/register', payload)
  return parseUserResponse(response)
}

export async function loginUser(
  payload: LoginRequest,
): Promise<TokenResponse> {
  const response = await post<unknown>('/auth/login', payload)
  return parseTokenResponse(response)
}

export async function getCurrentUser(
  accessToken: string,
): Promise<UserResponse> {
  const response = await get<unknown>('/auth/me', {
    headers: { Authorization: `Bearer ${accessToken}` },
  })
  return parseUserResponse(response)
}

export async function updateProfile(
  accessToken: string,
  payload: UpdateProfileRequest,
): Promise<UserResponse> {
  const response = await request<unknown>('/users/me', {
    method: 'PATCH',
    body: payload,
    headers: { Authorization: `Bearer ${accessToken}` },
  })
  return parseUserResponse(response)
}

export async function changePassword(
  accessToken: string,
  payload: ChangePasswordRequest,
): Promise<void> {
  await request<void>('/auth/change-password', {
    method: 'POST',
    body: payload,
    headers: { Authorization: `Bearer ${accessToken}` },
  })
}

export async function logoutUser(): Promise<{ message: string }> {
  const response = await request<unknown>('/auth/logout', { method: 'POST' })
  if (!isRecord(response) || typeof response.message !== 'string') {
    throw new Error('Unexpected response format: invalid logout payload')
  }
  return { message: response.message }
}