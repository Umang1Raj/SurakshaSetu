import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import i18n, { LANGUAGE_STORAGE_KEY, SUPPORTED_LANGUAGES } from './i18n'
import en from './i18n/locales/en.json'
import kn from './i18n/locales/kn.json'
import hi from './i18n/locales/hi.json'
import ta from './i18n/locales/ta.json'
import te from './i18n/locales/te.json'
import { Header } from './components/layout/Header'
import { Footer } from './components/layout/Footer'
import { SchemeDetails } from './components/schemes/SchemeDetails'
import { AssistantPanel } from './components/assistant/AssistantPanel'
import { AdminGovernancePanel } from './components/admin/AdminGovernancePanel'

function collectKeys(obj: Record<string, unknown>, prefix = ''): string[] {
  const keys: string[] = []
  for (const [k, v] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${k}` : k
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      keys.push(...collectKeys(v as Record<string, unknown>, path))
    } else {
      expect(typeof v).toBe('string')
      expect(String(v).trim().length).toBeGreaterThan(0)
      keys.push(path)
    }
  }
  return keys.sort()
}

describe('Multilingual i18n & Header Language Selector', () => {
  afterEach(() => {
    cleanup()
  })

  beforeEach(async () => {
    window.localStorage.clear()
    await i18n.changeLanguage('en')
  })

  it('defaults to English and renders all 5 native-script language options', () => {
    render(<Header backendStatus="connected" />)
    const select = screen.getByLabelText(/Language/i) as HTMLSelectElement
    expect(select.value).toBe('en')
    expect(select.options).toHaveLength(SUPPORTED_LANGUAGES.length)
    expect(Array.from(select.options).map((o) => o.text)).toEqual([
      'English',
      'ಕನ್ನಡ',
      'हिन्दी',
      'தமிழ்',
      'తెలుగు',
    ])
  })

  it('switches across Kannada, Hindi, Tamil, and Telugu and persists to localStorage', async () => {
    render(<Header backendStatus="connected" />)
    const select = screen.getByLabelText(/Language|ಭಾಷೆ|भाषा|மொழி|భాష/i)

    fireEvent.change(select, { target: { value: 'kn' } })
    expect(i18n.language).toBe('kn')
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe('kn')
    expect(screen.getByText('ಯೋಜನೆಗಳನ್ನು ಅನ್ವೇಷಿಸಿ')).toBeInTheDocument()

    fireEvent.change(select, { target: { value: 'hi' } })
    expect(i18n.language).toBe('hi')
    expect(screen.getByText('योजनाएँ देखें')).toBeInTheDocument()

    fireEvent.change(select, { target: { value: 'ta' } })
    expect(i18n.language).toBe('ta')
    expect(screen.getByText('திட்டங்களைக் கண்டறி')).toBeInTheDocument()

    fireEvent.change(select, { target: { value: 'te' } })
    expect(i18n.language).toBe('te')
    expect(screen.getByText('పథకాలను అన్వేషించండి')).toBeInTheDocument()
  })

  it('falls back to English for missing translation keys', async () => {
    await i18n.changeLanguage('kn')
    expect(i18n.t('hero.kicker')).toBe('ಸಾರ್ವಜನಿಕ ಸೌಲಭ್ಯಗಳಿಗೆ ನಿಮ್ಮ ಸೇತುವೆ')
    expect(i18n.t('nonexistent.key', { defaultValue: 'Fallback text' })).toBe('Fallback text')
  })

  it('maintains exact key parity across all 5 locale dictionaries', () => {
    const enKeys = collectKeys(en)
    for (const [code, bundle] of Object.entries({ kn, hi, ta, te })) {
      expect(collectKeys(bundle), `Key mismatch in ${code}.json`).toEqual(enKeys)
    }
  })

  it('localizes Header, Footer, and SchemeDetails (with dynamic translation notice) in Kannada', async () => {
    await i18n.changeLanguage('kn')
    render(
      <>
        <Header backendStatus="connected" />
        <SchemeDetails
          details={{
            scheme_id: 'SCH-SYN-1',
            name: 'Synthetic Education Assistance Scheme',
            official_name: 'Synthetic Education Assistance Scheme',
            summary: 'Synthetic test summary',
            jurisdiction: { level: 'state', name: 'Karnataka', state_or_ut_code: 'KA' },
            categories: ['education'],
            verification_status: 'unverified',
            last_verified_at: null,
            validity: { effective_from: null, effective_until: null, last_application_date: null },
            benefits: [],
            eligibility_criteria: [],
            required_documents: [],
            application_steps: [],
            official_portal_url: null,
            sources: [],
            missing_rule_ids: [],
            missing_source_ids: [],
          }}
          loading={false}
          error={null}
          onBack={() => {}}
        />
        <Footer backendStatus="connected" />
      </>
    )
    expect(screen.getByText('ಪ್ರಾರಂಭಿಸಿ')).toBeInTheDocument()
    expect(screen.getAllByText('ಬ್ಯಾಕೆಂಡ್ ಸಂಪರ್ಕಗೊಂಡಿದೆ').length).toBeGreaterThan(0)
    expect(screen.getByText('ಹುಡುಕಾಟ ಫಲಿತಾಂಶಗಳಿಗೆ ಹಿಂತಿರುಗಿ')).toBeInTheDocument()
    expect(screen.getByText(/ಡೈನಾಮಿಕ್ ಅನುವಾದ ಸೇವೆ/i)).toBeInTheDocument()
    expect(screen.getByText('ಮೇಲಕ್ಕೆ ಹೋಗಿ ↑')).toBeInTheDocument()
  })

  it('renders AssistantPanel and AdminGovernancePanel across all 5 languages', async () => {
    const cases: Array<[string, string, string]> = [
      ['en', 'Scheme Assistant (Explanatory Only)', 'Administrative Policy & Geography Governance'],
      ['kn', 'ಯೋಜನೆ ಸಹಾಯಕ (ವಿವರಣೆಗಾಗಿ ಮಾತ್ರ)', 'ಆಡಳಿತ ನೀತಿ ಮತ್ತು ಭೌಗೋಳಿಕ ನಿಯಂತ್ರಣ'],
      ['hi', 'योजना सहायक (केवल व्याख्यात्मक)', 'प्रशासनिक नीति और भूगोल गवर्नेंस'],
      ['ta', 'திட்ட உதவியாளர் (விளக்கத்திற்கு மட்டும்)', 'நிர்வாகக் கொள்கை & புவியியல் ஆளுகை'],
      ['te', 'పథకం సహాయకుడు (వివరణ కోసం మాత్రమే)', 'పరిపాలన విధానం & భౌగోళిక గవర్నెన్స్'],
    ]
    for (const [lang, assistantHeading, govHeading] of cases) {
      await i18n.changeLanguage(lang)
      render(
        <>
          <AssistantPanel />
          <AdminGovernancePanel />
        </>
      )
      expect(screen.getByText(assistantHeading)).toBeInTheDocument()
      expect(screen.getByText(govHeading)).toBeInTheDocument()
      cleanup()
    }
  })
})
