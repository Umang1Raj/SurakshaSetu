export interface HealthResponse {
  status: 'healthy'
  service: string
  version: string
}

export type ConnectionStatus = 'checking' | 'connected' | 'unavailable'
