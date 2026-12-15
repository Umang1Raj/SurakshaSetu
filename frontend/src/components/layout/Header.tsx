import { ArrowUpRight, Menu, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { SUPPORTED_LANGUAGES } from '../../i18n'
import { BackendStatus } from '../common/BackendStatus'
import type { ConnectionStatus } from '../../types/health'

interface HeaderProps {
  backendStatus: ConnectionStatus
  onNavigateHome?: () => void
  onNavigateExplore?: () => void
  onNavigateSection?: (sectionId: string) => void
  onGetStarted?: () => void
}

export function Header({
  backendStatus,
  onNavigateHome,
  onNavigateExplore,
  onNavigateSection,
  onGetStarted,
}: HeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false)
  const { t, i18n } = useTranslation()

  function handleSectionClick(e: React.MouseEvent<HTMLAnchorElement>, sectionId: string) {
    setMenuOpen(false)
    if (onNavigateSection) {
      e.preventDefault()
      onNavigateSection(sectionId)
    }
  }

  return (
    <header className="site-header">
      <div className="header-inner">
        <a
          className="brand"
          href="/"
          aria-label="SurakshaSetu home"
          onClick={(e) => {
            if (onNavigateHome) {
              e.preventDefault()
              onNavigateHome()
            }
          }}
        >
          <span className="brand-mark"><ShieldCheck size={21} strokeWidth={2.1} /></span>
          <span className="brand-name">suraksha<span>setu</span><small>{t('branding.tagline')}</small></span>
        </a>
        <button className="menu-toggle" type="button" aria-label="Toggle navigation" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>
          <Menu size={21} />
        </button>
        <nav className={`main-nav ${menuOpen ? 'main-nav--open' : ''}`} aria-label="Main navigation">
          <a
            href="/explore"
            onClick={(e) => {
              setMenuOpen(false)
              if (onNavigateExplore) {
                e.preventDefault()
                onNavigateExplore()
              }
            }}
          >
            {t('nav.exploreSchemes')}
          </a>
          <a href="/#how-it-works" onClick={(e) => handleSectionClick(e, 'how-it-works')}>
            {t('nav.howItWorks')}
          </a>
          <a href="/#about" onClick={(e) => handleSectionClick(e, 'about')}>
            {t('nav.about')}
          </a>
        </nav>
        <div className="header-actions">
          <select
            aria-label={t('nav.languageLabel')}
            value={i18n.language}
            onChange={(e) => void i18n.changeLanguage(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-sm text-slate-800"
          >
            {SUPPORTED_LANGUAGES.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.label}
              </option>
            ))}
          </select>
          <BackendStatus status={backendStatus} />
          <a
            className="header-link"
            href="/#homepage-search"
            onClick={(e) => {
              if (onGetStarted) {
                e.preventDefault()
                onGetStarted()
              }
            }}
          >
            {t('nav.getStarted')} <ArrowUpRight size={15} />
          </a>
        </div>
      </div>
    </header>
  )
}
