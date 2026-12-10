import { CheckCircle2, CircleHelp, LoaderCircle, WifiOff } from 'lucide-react'
import type { ConnectionStatus } from '../../types/health'

const statusCopy: Record<ConnectionStatus, { label: string; icon: typeof CheckCircle2 }> = {
  checking: { label: 'Checking connection', icon: LoaderCircle },
  connected: { label: 'Backend connected', icon: CheckCircle2 },
  unavailable: { label: 'Backend unavailable', icon: WifiOff },
}

export function BackendStatus({ status }: { status: ConnectionStatus }) {
  const { label, icon: Icon } = statusCopy[status]
  return (
    <span className={`connection connection--${status}`} role="status" aria-label={label} aria-live="polite">
      <Icon aria-hidden="true" size={15} className={status === 'checking' ? 'spin' : undefined} />
      {label}
    </span>
  )
}

export function PlannedBadge() {
  return <span className="planned-badge"><CircleHelp aria-hidden="true" size={12} /> Planned</span>
}
