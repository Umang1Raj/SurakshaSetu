import { useEffect, useState } from 'react'
import { fetchHealth, fetchRuntimeMode } from '../services/api'
import type { ConnectionStatus } from '../types/health'

export function useBackendHealthState(): {
  status: ConnectionStatus
  researchMode: boolean
  eligibilityEnabled: boolean
} {
  const [status, setStatus] = useState<ConnectionStatus>('checking')
  const [researchMode, setResearchMode] = useState(false)
  const [eligibilityEnabled, setEligibilityEnabled] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 5000)

    fetchHealth(controller.signal)
      .then(() => {
        setStatus('connected')
        return fetchRuntimeMode(controller.signal)
          .then((modeData) => {
            setResearchMode(Boolean(modeData.research_mode))
            setEligibilityEnabled(Boolean(modeData.eligibility_enabled))
          })
          .catch(() => {})
      })
      .catch(() => {
        setStatus('unavailable')
      })
      .finally(() => window.clearTimeout(timeout))

    return () => {
      window.clearTimeout(timeout)
      controller.abort()
    }
  }, [])

  return { status, researchMode, eligibilityEnabled }
}

export function useBackendHealth(): ConnectionStatus {
  return useBackendHealthState().status
}
