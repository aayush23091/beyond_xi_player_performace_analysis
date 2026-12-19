import type { HealthResponse } from '../types/api'
import { get } from '../lib/apiClient'

export async function checkHealth(): Promise<HealthResponse> {
  return get<HealthResponse>('/health')
}
