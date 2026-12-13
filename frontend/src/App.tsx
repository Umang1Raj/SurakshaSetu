import { ArrowDown, ArrowRight, Check, Globe2, LockKeyhole, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { CategoryGrid } from './components/categories/CategoryGrid'
import { PlannedBadge } from './components/common/BackendStatus'
import { Footer } from './components/layout/Footer'
import { Header } from './components/layout/Header'
import { SearchPanel } from './components/search/SearchPanel'
import { SchemeDetails } from './components/schemes/SchemeDetails'
import { EligibilityPanel } from './components/eligibility/EligibilityPanel'
import { AdminGovernancePanel } from './components/admin/AdminGovernancePanel'
import { AssistantPanel } from './components/assistant/AssistantPanel'
import { SchemeResults } from './components/schemes/SchemeResults'
import { useBackendHealth } from './hooks/useBackendHealth'
import { ApiError, fetchSchemeDetails, searchSchemes } from './services/api'
import type { SchemeCategory, SchemeDetails as SchemeDetailsData, SchemeSearchItem, SchemeSearchRequest } from './types/schemes'

const languages = [
  { value: 'en', label: 'English', state: 'working' },
  { value: 'kn', label: 'ಕನ್ನಡ · Kannada', state: 'planned' },
  { value: 'hi', label: 'हिन्दी · Hindi', state: 'planned' },
  { value: 'ta', label: 'தமிழ் · Tamil', state: 'planned' },
  { value: 'te', label: 'తెలుగు · Telugu', state: 'planned' },
]

export default function App() {
  const backendStatus = useBackendHealth()
  const [language, setLanguage] = useState('en')
  const [showGovernance, setShowGovernance] = useState(false)
  const [showAssistant, setShowAssistant] = useState(false)
  const [query, setQuery] = useState('')
  const [activeFilters, setActiveFilters] = useState<SchemeSearchRequest | null>(null)
  const [results, setResults] = useState<SchemeSearchItem[]>([])
  const [nextCursor, setNextCursor] = useState<string | null>(null)
  const [searchStarted, setSearchStarted] = useState(false)
  const [isSearching, setIsSearching] = useState(false)
  const [isLoadingMore, setIsLoadingMore] = useState(false)
  const [searchError, setSearchError] = useState<string | null>(null)
  const [selectedSchemeId, setSelectedSchemeId] = useState<string | null>(null)
  const [details, setDetails] = useState<SchemeDetailsData | null>(null)
  const [isLoadingDetails, setIsLoadingDetails] = useState(false)
  const [detailsError, setDetailsError] = useState<string | null>(null)
  const searchController = useRef<AbortController | null>(null)
  const detailsController = useRef<AbortController | null>(null)
  const searchSequence = useRef(0)
  const detailsSequence = useRef(0)

  useEffect(() => () => {
    searchController.current?.abort()
    detailsController.current?.abort()
  }, [])

  function messageFor(error: unknown): string {
    if (error instanceof ApiError) return error.message
    return 'We could not load scheme information right now. Please try again later.'
  }

  async function startSearch(filters: SchemeSearchRequest) {
    searchController.current?.abort()
    detailsController.current?.abort()
    const controller = new AbortController()
    searchController.current = controller
    const sequence = ++searchSequence.current
    ++detailsSequence.current
    setActiveFilters(filters)
    setResults([])
    setNextCursor(null)
    setSearchError(null)
    setSearchStarted(true)
    setSelectedSchemeId(null)
    setDetails(null)
    setDetailsError(null)
    setIsLoadingDetails(false)
    setIsLoadingMore(false)
    setIsSearching(true)
    try {
      const response = await searchSchemes(filters, controller.signal)
      if (sequence !== searchSequence.current) return
      setResults(response.items)
      setNextCursor(response.next_cursor)
    } catch (error) {
      if (controller.signal.aborted || sequence !== searchSequence.current) return
      setSearchError(messageFor(error))
    } finally {
      if (sequence === searchSequence.current) setIsSearching(false)
    }
  }

  function submitTextSearch(value: string) {
    const normalizedQuery = value.trim()
    setQuery(value)
    void startSearch({
      ...(normalizedQuery ? { query: normalizedQuery } : {}),
      language: 'en',
      limit: 10,
    })
  }

  function searchCategory(categories: SchemeCategory[]) {
    setQuery('')
    void startSearch({ categories, language: 'en', limit: 10 })
  }

  async function loadMore() {
    if (!activeFilters || !nextCursor || isLoadingMore) return
    searchController.current?.abort()
    const controller = new AbortController()
    searchController.current = controller
    const sequence = ++searchSequence.current
    setSearchError(null)
    setIsLoadingMore(true)
    try {
      const response = await searchSchemes({ ...activeFilters, cursor: nextCursor }, controller.signal)
      if (sequence !== searchSequence.current) return
      setResults((current) => {
        const knownIds = new Set(current.map((item) => item.scheme_id))
        const additions: SchemeSearchItem[] = []
        for (const item of response.items) {
          if (knownIds.has(item.scheme_id)) continue
          knownIds.add(item.scheme_id)
          additions.push(item)
        }
        return [...current, ...additions]
      })
      setNextCursor(response.next_cursor)
    } catch (error) {
      if (controller.signal.aborted || sequence !== searchSequence.current) return
      setSearchError(messageFor(error))
    } finally {
      if (sequence === searchSequence.current) setIsLoadingMore(false)
    }
  }

  async function openDetails(schemeId: string) {
    detailsController.current?.abort()
    const controller = new AbortController()
    detailsController.current = controller
    const sequence = ++detailsSequence.current
    setSelectedSchemeId(schemeId)
    setDetails(null)
    setDetailsError(null)
    setIsLoadingDetails(true)
    try {
      const response = await fetchSchemeDetails(schemeId, controller.signal)
      if (sequence === detailsSequence.current) setDetails(response)
    } catch (error) {
      if (controller.signal.aborted || sequence !== detailsSequence.current) return
      setDetailsError(messageFor(error))
    } finally {
      if (sequence === detailsSequence.current) setIsLoadingDetails(false)
    }
  }

  function returnToResults() {
    detailsController.current?.abort()
    ++detailsSequence.current
    setSelectedSchemeId(null)
    setDetails(null)
    setDetailsError(null)
    setIsLoadingDetails(false)
  }

  return (
    <div className="app-shell" id="home">
      <Header backendStatus={backendStatus} />
      <main>
        <section className="hero-section" id="discover">
          <div className="hero-wash" aria-hidden="true" />
          <div className="hero-content page-container">
            <div className="hero-copy">
              <div className="hero-kicker"><span className="kicker-line" /> YOUR BRIDGE TO PUBLIC BENEFITS</div>
              <h1>Support that’s<br />closer than <em>you think.</em></h1>
              <p className="hero-description">Discover government benefits that may support you and your family. Clear information, all in one place.</p>
              <a className="text-link" href="#categories">Explore by category <ArrowDown size={16} /></a>
            </div>
            <div className="hero-art" aria-hidden="true">
              <div className="sun-disc" />
              <div className="art-orbit art-orbit--one" /><div className="art-orbit art-orbit--two" />
              <div className="art-bridge"><div className="bridge-top" /><div className="bridge-arch" /><div className="bridge-pier bridge-pier--left" /><div className="bridge-pier bridge-pier--right" /><div className="bridge-base" /></div>
              <div className="art-leaf art-leaf--one" /><div className="art-leaf art-leaf--two" />
              <div className="art-stamp"><span>01</span><small>ONE<br />CLEAR<br />START</small></div>
              <div className="art-caption">A little clarity<br />can go a long way.</div>
            </div>
            <div className="hero-vertical-note">PUBLIC SERVICES · MADE HUMAN</div>
          </div>
          <div className="hero-bottom page-container"><span><LockKeyhole size={14} /> Your details stay yours. We only ask what’s needed.</span><span>BUILT FOR BHARAT <i>✳</i></span></div>
        </section>

        <section className="discovery-section page-container" aria-label="Start discovering benefits">
          <div className="discovery-layout">
            <div className="discovery-intro">
              <span className="section-number">01 <span>— DISCOVER</span></span>
              <h2>A good place<br />to <em>begin.</em></h2>
              <p>Tell us what matters to you, or find your way through the categories.</p>
            </div>
            <SearchPanel
              query={query}
              loading={isSearching}
              error={searchError}
              onQueryChange={setQuery}
              onSearch={submitTextSearch}
            />
          </div>
          <div className="category-heading" id="categories">
            <div><span className="eyebrow">FIND YOUR PATH</span><h2>Explore by category</h2></div>
            <p>Browse schemes by the kind of support<br />you are looking for.</p>
          </div>
          <CategoryGrid onSelect={searchCategory} />
          {searchStarted && (
            <div className="discovery-output" id="results">
              {selectedSchemeId ? (
                <>
                  <SchemeDetails
                    details={details}
                    loading={isLoadingDetails}
                    error={detailsError}
                    onBack={returnToResults}
                  />
                  {details && !isLoadingDetails && (
                    <EligibilityPanel
                      schemeId={details.scheme_id}
                      rules={details.eligibility_criteria ?? []}
                    />
                  )}
                </>
              ) : (
                <SchemeResults
                  items={results}
                  loading={isSearching}
                  loadingMore={isLoadingMore}
                  hasMore={Boolean(nextCursor)}
                  onLoadMore={() => void loadMore()}
                  onSelect={(schemeId) => void openDetails(schemeId)}
                />
              )}
            </div>
          )}
        </section>

        <section className="how-section" id="how-it-works">
          <div className="page-container how-inner">
            <div className="how-heading"><span className="eyebrow">A CLEARER WAY FORWARD</span><h2>Public support,<br /><em>without the maze.</em></h2><p>Finding the right information shouldn’t be another hurdle. We’re building a simpler way to take your next step.</p></div>
            <div className="steps-list">
              <article className="step-item"><span className="step-count">01</span><div><h3>Start with your need</h3><p>Tell us what kind of support you’re looking for, in your own words.</p></div><span className="step-icon"><Sparkles size={19} /></span></article>
              <article className="step-item"><span className="step-count">02</span><div><h3>Understand your options</h3><p>Review clear, source-backed information about benefits and next steps.</p></div><span className="step-icon"><Globe2 size={19} /></span></article>
              <article className="step-item"><span className="step-count">03</span><div><h3>Move forward with confidence</h3><p>Know what to prepare and where to go on the official portal.</p></div><span className="step-icon"><Check size={19} /></span></article>
              <div className="planned-callout"><span className="callout-spark">✳</span><p>Explore source-backed information and take your next step.<br /><strong>Check official sources before applying.</strong></p><span className="callout-arrow"><ArrowRight size={17} /></span></div>
            </div>
          </div>
        </section>

        <section className="language-section page-container" aria-labelledby="language-title">
          <div className="language-copy"><span className="eyebrow">YOUR LANGUAGE, YOUR WAY</span><h2 id="language-title">More languages.<br /><em>More access.</em></h2><p>English is available today. We’re preparing more languages so support can feel closer to home.</p></div>
          <div className="language-panel">
            <label htmlFor="language-select"><Globe2 size={17} /> Choose your language</label>
            <select id="language-select" value={language} onChange={(event) => setLanguage(event.target.value)}>
              {languages.map((item) => <option value={item.value} key={item.value} disabled={item.state === 'planned'}>{item.label}{item.state === 'planned' ? ' — planned' : ' — available'}</option>)}
            </select>
            <div className="language-availability"><span className="language-live-dot" /> English interface <strong>Available</strong></div>
            <div className="language-planned"><PlannedBadge /> Kannada, Hindi, Tamil &amp; Telugu</div>
            <p className="language-note">Additional languages will appear here after translation quality is reviewed.</p>
          </div>
        </section>
        <section className="closing-band"><div className="page-container closing-inner"><span>THE NEXT STEP STARTS WITH CLARITY</span><a href="#discover">Find your starting point <ArrowRight size={16} /></a></div></section>
        <section className="page-container" aria-label="Assistant and governance tools" style={{ paddingBottom: '2rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem' }}>
            <button
              type="button"
              className="secondary-button"
              onClick={() => setShowAssistant((prev) => !prev)}
            >
              {showAssistant ? 'Hide Scheme Assistant' : 'Open Scheme Assistant'}
            </button>
            <button
              type="button"
              className="secondary-button"
              onClick={() => setShowGovernance((prev) => !prev)}
            >
              {showGovernance ? 'Hide Governance Dashboard' : 'Open Governance Dashboard'}
            </button>
          </div>
          {showAssistant && <AssistantPanel initialSchemeId={details?.scheme_id ?? ''} />}
          {showGovernance && <AdminGovernancePanel />}
        </section>
      </main>
      <Footer backendStatus={backendStatus} />
    </div>
  )
}
