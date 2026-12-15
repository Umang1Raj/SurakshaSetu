export interface HealthResponse {
  status: 'healthy'
  service: string
  version: string
  research_mode?: boolean
}

export type ConnectionStatus = 'checking' | 'connected' | 'unavailable'
