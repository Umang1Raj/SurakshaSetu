import { ArrowUpRight, Menu, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { BackendStatus } from '../common/BackendStatus'
import type { ConnectionStatus } from '../../types/health'

export function Header({ backendStatus }: { backendStatus: ConnectionStatus }) {
  const [menuOpen, setMenuOpen] = useState(false)
  return (
    <header className="site-header">
      <div className="header-inner">
        <a className="brand" href="#home" aria-label="SurakshaSetu home">
          <span className="brand-mark"><ShieldCheck size={21} strokeWidth={2.1} /></span>
          <span className="brand-name">suraksha<span>setu</span><small>BENEFITS, MADE CLEARER</small></span>
        </a>
        <button className="menu-toggle" type="button" aria-label="Toggle navigation" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>
          <Menu size={21} />
        </button>
        <nav className={`main-nav ${menuOpen ? 'main-nav--open' : ''}`} aria-label="Main navigation">
          <a href="#discover" onClick={() => setMenuOpen(false)}>Discover benefits</a>
          <a href="#how-it-works" onClick={() => setMenuOpen(false)}>How it works</a>
          <a href="#about" onClick={() => setMenuOpen(false)}>About us</a>
        </nav>
        <div className="header-actions">
          <BackendStatus status={backendStatus} />
          <a className="header-link" href="#discover">Get started <ArrowUpRight size={15} /></a>
        </div>
      </div>
    </header>
  )
}
