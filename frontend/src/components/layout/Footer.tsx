import { Heart, ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { BackendStatus } from '../common/BackendStatus'
import type { ConnectionStatus } from '../../types/health'

export function Footer({ backendStatus }: { backendStatus: ConnectionStatus }) {
  const { t } = useTranslation()
  return (
    <footer className="site-footer">
      <div className="footer-main">
        <div className="footer-brand-block">
          <a className="brand brand--footer" href="#home">
            <span className="brand-mark"><ShieldCheck size={19} /></span>
            <span className="brand-name">suraksha<span>setu</span></span>
          </a>
          <p>{t('footer.tagline')}</p>
        </div>
        <div className="footer-note"><span className="footer-note-icon"><Heart size={16} /></span><p>{t('footer.noteLine1')}<br /><strong>{t('footer.noteLine2')}</strong></p></div>
        <div className="footer-meta"><BackendStatus status={backendStatus} /><span>{t('footer.copyright')}</span></div>
      </div>
      <div className="footer-bottom"><span>{t('footer.disclaimer')}</span><a href="#home">{t('footer.backToTop')}</a></div>
    </footer>
  )
}
