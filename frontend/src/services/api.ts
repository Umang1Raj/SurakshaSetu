import type { HealthResponse } from '../types/health'

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/health`, {
    headers: { Accept: 'application/json' },
    signal,
  })

  if (!response.ok) {
    throw new Error(`Health request failed with status ${response.status}`)
  }

  const payload: unknown = await response.json()
  if (
    typeof payload !== 'object' ||
    payload === null ||
    !('status' in payload) || payload.status !== 'healthy' ||
    !('service' in payload) || typeof payload.service !== 'string' ||
    !('version' in payload) || typeof payload.version !== 'string'
  ) {
    throw new Error('Health response did not match the expected contract')
  }

  return payload as HealthResponse
}
