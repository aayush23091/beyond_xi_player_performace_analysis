/**
 * Build a safe, same-origin redirect path from an untrusted `from` value.
 * - Must be a relative path starting with `/`.
 * - Must not be protocol-relative (`//`) or an absolute URL.
 * - Never redirects back to login/signup, which would cause redirect loops.
 */
export function buildSafeRedirectPath(from?: string | null): string {
  const candidate = from ?? '/dashboard'

  if (typeof candidate !== 'string' || candidate === '') {
    return '/dashboard'
  }
  if (!candidate.startsWith('/') || candidate.startsWith('//')) {
    return '/dashboard'
  }
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(candidate)) {
    return '/dashboard'
  }

  const lower = candidate.toLowerCase()
  if (
    lower === '/login' ||
    lower === '/signup' ||
    lower.startsWith('/login?') ||
    lower.startsWith('/signup?')
  ) {
    return '/dashboard'
  }

  return candidate
}
