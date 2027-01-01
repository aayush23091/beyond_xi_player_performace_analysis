import { ApiError, NetworkError, TimeoutError } from './apiClient'

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function humanizeValidationDetail(detail: unknown): string {
  if (typeof detail === 'string') {
    const cleaned = detail.replace(/^Value error, /, '')
    return cleaned.charAt(0).toUpperCase() + cleaned.slice(1)
  }

  if (Array.isArray(detail)) {
    const messages = detail
      .filter(isRecord)
      .map((item) => (typeof item.msg === 'string' ? item.msg : null))
      .filter((message): message is string => message !== null)
      .map((message) => message.replace(/^Value error, /, ''))
      .map((message) => message.charAt(0).toUpperCase() + message.slice(1))

    if (messages.length > 0) {
      return messages.join(' ')
    }
  }

  if (isRecord(detail) && typeof detail.message === 'string') {
    return detail.message.charAt(0).toUpperCase() + detail.message.slice(1)
  }

  return 'Please check your input and try again.'
}

export function getApiErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 401:
        return 'Invalid email or password.'
      case 409:
        return 'An account with this email already exists.'
      case 400: {
        if (typeof error.detail === 'string') {
          return humanizeValidationDetail(error.detail)
        }
        return 'The request could not be completed. Please try again.'
      }
      case 422:
        return humanizeValidationDetail(error.detail)
      case 429:
        return 'Too many attempts. Please wait a moment and try again.'
      case 503:
        return 'The authentication service is temporarily unavailable. Please try again.'
      case 500:
      case 502:
      case 504:
        return 'Something went wrong on our side. Please try again.'
      default:
        return `Request failed (HTTP ${error.status}). Please try again.`
    }
  }

  if (error instanceof NetworkError) {
    return 'Network error. Check your connection and try again.'
  }

  if (error instanceof TimeoutError) {
    return 'The request timed out. Please try again.'
  }

  if (error instanceof Error && error.message.trim() !== '') {
    return error.message
  }

  return 'Unable to complete the request. Please try again.'
}