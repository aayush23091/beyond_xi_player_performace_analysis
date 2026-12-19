export function getApiBaseUrl(): string {
  const url = import.meta.env.VITE_API_BASE_URL as string | undefined
  if (!url) {
    throw new Error(
      'VITE_API_BASE_URL is not defined. Copy .env.example to .env and set it.',
    )
  }
  return url.replace(/\/+$/, '')
}
