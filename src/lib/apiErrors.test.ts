import { describe, expect, it } from 'vitest'
import { ApiError, NetworkError, TimeoutError } from './apiClient'
import { getApiErrorMessage } from './apiErrors'

describe('getApiErrorMessage', () => {
  it('maps 401 to a generic credentials message', () => {
    expect(getApiErrorMessage(new ApiError(401, 'Invalid credentials'))).toBe(
      'Invalid email or password.',
    )
  })

  it('maps 409 to a duplicate email message', () => {
    expect(
      getApiErrorMessage(new ApiError(409, 'Email already registered')),
    ).toBe('An account with this email already exists.')
  })

  it('formats a 422 validation array', () => {
    const error = new ApiError(422, [
      {
        type: 'value_error',
        loc: ['body', 'password'],
        msg: 'Value error, password must contain an uppercase letter',
      },
    ])

    expect(getApiErrorMessage(error)).toBe(
      'Password must contain an uppercase letter',
    )
  })

  it('formats a 422 string detail', () => {
    expect(getApiErrorMessage(new ApiError(422, 'Passwords do not match'))).toBe(
      'Passwords do not match',
    )
  })

  it('formats a 400 detail message', () => {
    expect(
      getApiErrorMessage(new ApiError(400, 'Current password is incorrect')),
    ).toBe('Current password is incorrect')
  })

  it('maps network and timeout failures', () => {
    expect(getApiErrorMessage(new NetworkError(new TypeError('offline')))).toBe(
      'Network error. Check your connection and try again.',
    )
    expect(getApiErrorMessage(new TimeoutError())).toBe(
      'The request timed out. Please try again.',
    )
  })

  it('falls back for unexpected errors', () => {
    expect(getApiErrorMessage(new Error('Something unexpected'))).toBe(
      'Something unexpected',
    )
    expect(getApiErrorMessage(null)).toBe(
      'Unable to complete the request. Please try again.',
    )
  })
})