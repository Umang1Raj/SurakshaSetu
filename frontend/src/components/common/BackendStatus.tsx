import { CheckCircle2, CircleHelp, LoaderCircle, WifiOff } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { ConnectionStatus } from '../../types/health'

const statusIcons: Record<ConnectionStatus, typeof CheckCircle2> = {
  checking: LoaderCircle,
  connected: CheckCircle2,
  unavailable: WifiOff,
}

export function BackendStatus({ status }: { status: ConnectionStatus }) {
  const { t } = useTranslation()
  const Icon = statusIcons[status]
  const label = t(`status.${status}`)
  return (
    <span className={`connection connection--${status}`} role="status" aria-label={label} aria-live="polite">
      <Icon aria-hidden="true" size={15} className={status === 'checking' ? 'spin' : undefined} />
      {label}
    </span>
  )
}

export function PlannedBadge() {
  const { t } = useTranslation()
  return <span className="planned-badge"><CircleHelp aria-hidden="true" size={12} /> {t('status.planned')}</span>
}
