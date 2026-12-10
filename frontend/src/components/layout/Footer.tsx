import { Heart, ShieldCheck } from 'lucide-react'
import { BackendStatus } from '../common/BackendStatus'
import type { ConnectionStatus } from '../../types/health'

export function Footer({ backendStatus }: { backendStatus: ConnectionStatus }) {
  return (
    <footer className="site-footer" id="about">
      <div className="footer-main">
        <div className="footer-brand-block">
          <a className="brand brand--footer" href="#home">
            <span className="brand-mark"><ShieldCheck size={19} /></span>
            <span className="brand-name">suraksha<span>setu</span></span>
          </a>
          <p>Making public benefits easier to find, understand and access.</p>
        </div>
        <div className="footer-note"><span className="footer-note-icon"><Heart size={16} /></span><p>Built for everyone.<br /><strong>Rooted in trust.</strong></p></div>
        <div className="footer-meta"><BackendStatus status={backendStatus} /><span>© 2026 SurakshaSetu</span></div>
      </div>
      <div className="footer-bottom"><span>Information is for guidance. Always confirm details with the official government source.</span><a href="#home">Back to top ↑</a></div>
    </footer>
  )
}
