import { useEffect, useState } from 'react'
import { fetchHealth } from '../services/api'
import type { ConnectionStatus } from '../types/health'

export function useBackendHealth() {
  const [status, setStatus] = useState<ConnectionStatus>('checking')

  useEffect(() => {
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 5000)

    fetchHealth(controller.signal)
      .then(() => setStatus('connected'))
      .catch(() => {
        setStatus('unavailable')
      })
      .finally(() => window.clearTimeout(timeout))

    return () => {
      window.clearTimeout(timeout)
      controller.abort()
    }
  }, [])

  return status
}
