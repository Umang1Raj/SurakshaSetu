import { ArrowLeft, ArrowRight, Check, Compass, Globe2, Home, LockKeyhole, MapPin, Search, Sparkles } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import './i18n'
import { SUPPORTED_LANGUAGES } from './i18n'
import { CATEGORY_OPTIONS, CategoryGrid } from './components/categories/CategoryGrid'
import { Breadcrumb, type BreadcrumbItem } from './components/common/Breadcrumb'
import { Footer } from './components/layout/Footer'
import { Header } from './components/layout/Header'
import { SearchPanel } from './components/search/SearchPanel'
import { SchemeDetails } from './components/schemes/SchemeDetails'
import { EligibilityPanel } from './components/eligibility/EligibilityPanel'
import { AdminGovernancePanel } from './components/admin/AdminGovernancePanel'
import { AssistantPanel } from './components/assistant/AssistantPanel'
import { SchemeResults } from './components/schemes/SchemeResults'
import { useBackendHealthState } from './hooks/useBackendHealth'
import { ApiError, fetchSchemeDetails, searchSchemes } from './services/api'
import {
  buildExploreUrl,
  buildSchemeUrl,
  buildSearchUrl,
  parseRoute,
  type AppRoute,
} from './utils/routing'
import type {
  SchemeCategory,
  SchemeDetails as SchemeDetailsData,
  SchemeSearchItem,
  SchemeSearchRequest,
} from './types/schemes'

interface SchemeOrigin {
  kind: 'home' | 'search' | 'explore'
  returnUrl: string
  categoryKey?: string | null
  jurisdictionCode?: string | null
}

function selectedCategoryValues(key: string | null): SchemeCategory[] | undefined {
  if (!key) return undefined
  return CATEGORY_OPTIONS.find((item) => item.key === key)?.values
}

function jurisdictionFilterForCode(code: string | null): SchemeSearchRequest['jurisdiction'] {
  if (!code) return undefined
  if (code.toUpperCase() === 'CENTRAL') {
    return { level: 'central', name: 'India' }
  }
  return { level: 'state', state_or_ut_code: code.toUpperCase() }
}

function computeCategoryCounts(items: SchemeSearchItem[]): Record<string, number> {
  const counts: Record<string, number> = {}
  for (const opt of CATEGORY_OPTIONS) {
    counts[opt.key] = items.filter((item) =>
      item.categories.some((cat) => opt.values.includes(cat)),
    ).length
  }
  return counts
}

export default function App() {
  const { t, i18n } = useTranslation()
  const { status: backendStatus, researchMode, eligibilityEnabled } = useBackendHealthState()
  const [route, setRoute] = useState<AppRoute>(() =>
    parseRoute(window.location.pathname, window.location.search),
  )
  const [showGovernance, setShowGovernance] = useState(false)
  const [showAssistant, setShowAssistant] = useState(false)

  // --- Independent Search State (/search & homepage search) ---
  const [searchQuery, setSearchQuery] = useState(() => (route.kind === 'search' ? route.query : ''))
  const [searchCategoryKey, setSearchCategoryKey] = useState<string | null>(() =>
    route.kind === 'search' ? route.categoryKey : null,
  )
  const [searchJurisdictionCode, setSearchJurisdictionCode] = useState<string | null>(() =>
    route.kind === 'search' ? route.jurisdictionCode : null,
  )
  const [searchActiveFilters, setSearchActiveFilters] = useState<SchemeSearchRequest | null>(null)
  const [searchResults, setSearchResults] = useState<SchemeSearchItem[]>([])
  const [searchNextCursor, setSearchNextCursor] = useState<string | null>(null)
  const [searchStarted, setSearchStarted] = useState(false)
  const [isSearching, setIsSearching] = useState(false)
  const [isLoadingMoreSearch, setIsLoadingMoreSearch] = useState(false)
  const [searchError, setSearchError] = useState<string | null>(null)
  const searchController = useRef<AbortController | null>(null)
  const searchSequence = useRef(0)
  const searchScrollRef = useRef(0)

  // --- Independent Explore State (/explore, /explore/:category, /explore/location/:code) ---
  const [exploreCategoryKey, setExploreCategoryKey] = useState<string | null>(() =>
    route.kind === 'explore' ? route.categoryKey : null,
  )
  const [exploreJurisdictionCode, setExploreJurisdictionCode] = useState<string | null>(() =>
    route.kind === 'explore' ? route.jurisdictionCode : null,
  )
  const [exploreActiveFilters, setExploreActiveFilters] = useState<SchemeSearchRequest | null>(null)
  const [exploreResults, setExploreResults] = useState<SchemeSearchItem[]>([])
  const [exploreNextCursor, setExploreNextCursor] = useState<string | null>(null)
  const [exploreStarted, setExploreStarted] = useState(false)
  const [isExploring, setIsExploring] = useState(false)
  const [isLoadingMoreExplore, setIsLoadingMoreExplore] = useState(false)
  const [exploreError, setExploreError] = useState<string | null>(null)
  const [exploreCounts, setExploreCounts] = useState<Record<string, number> | undefined>(undefined)
  const exploreController = useRef<AbortController | null>(null)
  const exploreSequence = useRef(0)
  const exploreScrollRef = useRef(0)

  // --- Scheme Details State (/schemes/:schemeId) ---
  const [details, setDetails] = useState<SchemeDetailsData | null>(null)
  const [isLoadingDetails, setIsLoadingDetails] = useState(false)
  const [detailsError, setDetailsError] = useState<string | null>(null)
  const [detailsNotFound, setDetailsNotFound] = useState(false)
  const detailsController = useRef<AbortController | null>(null)
  const detailsSequence = useRef(0)

  const schemeOriginRef = useRef<SchemeOrigin>({ kind: 'explore', returnUrl: '/explore' })

  const navigate = useCallback((to: string, options?: { replace?: boolean; restoreScrollY?: number }) => {
    if (options?.replace) {
      window.history.replaceState(null, '', to)
    } else {
      window.history.pushState(null, '', to)
    }
    const next = parseRoute(window.location.pathname, window.location.search)
    setRoute(next)
    if (typeof options?.restoreScrollY === 'number') {
      const targetY = options.restoreScrollY
      requestAnimationFrame(() => window.scrollTo(0, targetY))
    } else {
      window.scrollTo(0, 0)
    }
  }, [])

  useEffect(() => () => {
    searchController.current?.abort()
    exploreController.current?.abort()
    detailsController.current?.abort()
  }, [])

  useEffect(() => {
    function handlePopState() {
      const next = parseRoute(window.location.pathname, window.location.search)
      setRoute(next)
      if (next.kind !== 'scheme') {
        detailsController.current?.abort()
        ++detailsSequence.current
        setDetailsError(null)
        setDetailsNotFound(false)
        setIsLoadingDetails(false)
      }
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  function messageFor(error: unknown): string {
    if (error instanceof ApiError) return error.message
    return 'We could not load scheme information right now. Please try again later.'
  }

  function isSameRequest(a: SchemeSearchRequest | null, b: SchemeSearchRequest): boolean {
    if (!a) return false
    const aq = (a.query ?? '').trim().toLowerCase()
    const bq = (b.query ?? '').trim().toLowerCase()
    const ac = [...(a.categories ?? [])].sort().join(',')
    const bc = [...(b.categories ?? [])].sort().join(',')
    const aj = JSON.stringify(a.jurisdiction ?? null)
    const bj = JSON.stringify(b.jurisdiction ?? null)
    return aq === bq && ac === bc && aj === bj && a.language === b.language && a.limit === b.limit
  }

  async function startSearch(filters: SchemeSearchRequest, force = false) {
    if (!force && !searchError && isSameRequest(searchActiveFilters, filters) && searchStarted) {
      return
    }
    searchController.current?.abort()
    const controller = new AbortController()
    searchController.current = controller
    const sequence = ++searchSequence.current
    setSearchActiveFilters(filters)
    setSearchResults([])
    setSearchNextCursor(null)
    setSearchError(null)
    setSearchStarted(true)
    setIsLoadingMoreSearch(false)
    setIsSearching(true)
    try {
      const response = await searchSchemes(filters, controller.signal)
      if (sequence !== searchSequence.current) return
      setSearchResults(response.items)
      setSearchNextCursor(response.next_cursor)
    } catch (error) {
      if (controller.signal.aborted || sequence !== searchSequence.current) return
      setSearchError(messageFor(error))
    } finally {
      if (sequence === searchSequence.current) setIsSearching(false)
    }
  }

  async function startExplore(filters: SchemeSearchRequest, force = false) {
    if (!force && !exploreError && isSameRequest(exploreActiveFilters, filters) && exploreStarted) {
      return
    }
    exploreController.current?.abort()
    const controller = new AbortController()
    exploreController.current = controller
    const sequence = ++exploreSequence.current
    setExploreActiveFilters(filters)
    setExploreResults([])
    setExploreNextCursor(null)
    setExploreError(null)
    setExploreStarted(true)
    setIsLoadingMoreExplore(false)
    setIsExploring(true)
    try {
      const response = await searchSchemes(filters, controller.signal)
      if (sequence !== exploreSequence.current) return
      setExploreResults(response.items)
      setExploreNextCursor(response.next_cursor)
      if (!filters.categories && !filters.jurisdiction && !filters.query) {
        setExploreCounts(computeCategoryCounts(response.items))
      }
    } catch (error) {
      if (controller.signal.aborted || sequence !== exploreSequence.current) return
      setExploreError(messageFor(error))
    } finally {
      if (sequence === exploreSequence.current) setIsExploring(false)
    }
  }

  // Load scheme details when route is /schemes/:schemeId
  useEffect(() => {
    if (route.kind === 'scheme') {
      if (details?.scheme_id === route.schemeId && !detailsError && !detailsNotFound) {
        return
      }
      detailsController.current?.abort()
      const controller = new AbortController()
      detailsController.current = controller
      const sequence = ++detailsSequence.current
      setDetails(null)
      setDetailsError(null)
      setDetailsNotFound(false)
      setIsLoadingDetails(true)
      void fetchSchemeDetails(route.schemeId, controller.signal)
        .then((response) => {
          if (sequence === detailsSequence.current) setDetails(response)
        })
        .catch((error: unknown) => {
          if (controller.signal.aborted || sequence !== detailsSequence.current) return
          if (error instanceof ApiError && error.status === 404) {
            setDetailsNotFound(true)
          }
          setDetailsError(messageFor(error))
        })
        .finally(() => {
          if (sequence === detailsSequence.current) setIsLoadingDetails(false)
        })
    }
  }, [route])

  // Sync /search route URL params into independent Search state
  useEffect(() => {
    if (route.kind === 'search') {
      setSearchQuery(route.query)
      setSearchCategoryKey(route.categoryKey)
      setSearchJurisdictionCode(route.jurisdictionCode)
      const cats = selectedCategoryValues(route.categoryKey)
      const jur = jurisdictionFilterForCode(route.jurisdictionCode)
      void startSearch({
        ...(route.query.trim() ? { query: route.query.trim() } : {}),
        ...(cats && cats.length > 0 ? { categories: cats } : {}),
        ...(jur ? { jurisdiction: jur } : {}),
        language: 'en',
        limit: 10,
      })
    }
  }, [route])

  // Sync /explore route URL params into independent Explore state
  useEffect(() => {
    if (route.kind === 'explore') {
      setExploreCategoryKey(route.categoryKey)
      setExploreJurisdictionCode(route.jurisdictionCode)
      const cats = selectedCategoryValues(route.categoryKey)
      const jur = jurisdictionFilterForCode(route.jurisdictionCode)
      void startExplore({
        ...(cats && cats.length > 0 ? { categories: cats } : {}),
        ...(jur ? { jurisdiction: jur } : {}),
        language: 'en',
        limit: cats || jur ? 10 : 50,
      })
    }
  }, [route])

  function submitTextSearch(value: string) {
    const normalizedQuery = value.trim()
    const categories = searchActiveFilters?.categories ?? selectedCategoryValues(searchCategoryKey)
    const jurisdiction = jurisdictionFilterForCode(searchJurisdictionCode)
    setSearchQuery(value)
    if (route.kind === 'search') {
      window.history.replaceState(null, '', buildSearchUrl(normalizedQuery, searchCategoryKey, searchJurisdictionCode))
    }
    void startSearch({
      ...(normalizedQuery ? { query: normalizedQuery } : {}),
      ...(categories && categories.length > 0 ? { categories } : {}),
      ...(jurisdiction ? { jurisdiction } : {}),
      language: 'en',
      limit: 10,
    }, Boolean(searchError))
  }

  function searchByCategoryOnSearch(categories: SchemeCategory[], categoryKey?: string) {
    setSearchCategoryKey(categoryKey ?? null)
    const normalizedQuery = searchQuery.trim()
    const jurisdiction = jurisdictionFilterForCode(searchJurisdictionCode)
    if (route.kind === 'search') {
      window.history.replaceState(null, '', buildSearchUrl(normalizedQuery, categoryKey ?? null, searchJurisdictionCode))
    }
    void startSearch({
      ...(normalizedQuery ? { query: normalizedQuery } : {}),
      categories,
      ...(jurisdiction ? { jurisdiction } : {}),
      language: 'en',
      limit: 10,
    }, Boolean(searchError))
  }

  function selectSearchJurisdiction(code: string | null) {
    setSearchJurisdictionCode(code)
    const normalizedQuery = searchQuery.trim()
    const cats = selectedCategoryValues(searchCategoryKey)
    const jur = jurisdictionFilterForCode(code)
    if (route.kind === 'search') {
      window.history.replaceState(null, '', buildSearchUrl(normalizedQuery, searchCategoryKey, code))
    }
    void startSearch({
      ...(normalizedQuery ? { query: normalizedQuery } : {}),
      ...(cats && cats.length > 0 ? { categories: cats } : {}),
      ...(jur ? { jurisdiction: jur } : {}),
      language: 'en',
      limit: 10,
    }, true)
  }

  function clearSearchQueryFilter() {
    setSearchQuery('')
    const cats = searchActiveFilters?.categories ?? selectedCategoryValues(searchCategoryKey)
    const jur = jurisdictionFilterForCode(searchJurisdictionCode)
    if (route.kind === 'search') {
      window.history.replaceState(null, '', buildSearchUrl('', searchCategoryKey, searchJurisdictionCode))
    }
    void startSearch({
      ...(cats && cats.length > 0 ? { categories: cats } : {}),
      ...(jur ? { jurisdiction: jur } : {}),
      language: 'en',
      limit: 10,
    }, true)
  }

  function clearSearchCategoryFilter() {
    setSearchCategoryKey(null)
    const normalizedQuery = searchQuery.trim()
    const jur = jurisdictionFilterForCode(searchJurisdictionCode)
    if (route.kind === 'search') {
      window.history.replaceState(null, '', buildSearchUrl(normalizedQuery, null, searchJurisdictionCode))
    }
    void startSearch({
      ...(normalizedQuery ? { query: normalizedQuery } : {}),
      ...(jur ? { jurisdiction: jur } : {}),
      language: 'en',
      limit: 10,
    }, true)
  }

  function clearAllSearchFilters() {
    searchController.current?.abort()
    ++searchSequence.current
    setSearchQuery('')
    setSearchCategoryKey(null)
    setSearchJurisdictionCode(null)
    setSearchActiveFilters(null)
    setSearchResults([])
    setSearchNextCursor(null)
    setSearchError(null)
    setIsSearching(false)
    setSearchStarted(false)
    if (route.kind === 'search') {
      window.history.replaceState(null, '', '/search')
    }
  }

  function selectSearchSuggestion(suggestion: string) {
    setSearchQuery(suggestion)
    setSearchCategoryKey(null)
    const jur = jurisdictionFilterForCode(searchJurisdictionCode)
    if (route.kind === 'search') {
      window.history.replaceState(null, '', buildSearchUrl(suggestion, null, searchJurisdictionCode))
    }
    void startSearch({
      query: suggestion,
      ...(jur ? { jurisdiction: jur } : {}),
      language: 'en',
      limit: 10,
    }, Boolean(searchError))
  }

  async function loadMoreSearch() {
    if (!searchActiveFilters || !searchNextCursor || isLoadingMoreSearch) return
    searchController.current?.abort()
    const controller = new AbortController()
    searchController.current = controller
    const sequence = ++searchSequence.current
    setSearchError(null)
    setIsLoadingMoreSearch(true)
    try {
      const response = await searchSchemes({ ...searchActiveFilters, cursor: searchNextCursor }, controller.signal)
      if (sequence !== searchSequence.current) return
      setSearchResults((current) => {
        const knownIds = new Set(current.map((item) => item.scheme_id))
        return [...current, ...response.items.filter((item) => !knownIds.has(item.scheme_id))]
      })
      setSearchNextCursor(response.next_cursor)
    } catch (error) {
      if (controller.signal.aborted || sequence !== searchSequence.current) return
      setSearchError(messageFor(error))
    } finally {
      if (sequence === searchSequence.current) setIsLoadingMoreSearch(false)
    }
  }

  async function loadMoreExplore() {
    if (!exploreActiveFilters || !exploreNextCursor || isLoadingMoreExplore) return
    exploreController.current?.abort()
    const controller = new AbortController()
    exploreController.current = controller
    const sequence = ++exploreSequence.current
    setExploreError(null)
    setIsLoadingMoreExplore(true)
    try {
      const response = await searchSchemes({ ...exploreActiveFilters, cursor: exploreNextCursor }, controller.signal)
      if (sequence !== exploreSequence.current) return
      setExploreResults((current) => {
        const knownIds = new Set(current.map((item) => item.scheme_id))
        return [...current, ...response.items.filter((item) => !knownIds.has(item.scheme_id))]
      })
      setExploreNextCursor(response.next_cursor)
    } catch (error) {
      if (controller.signal.aborted || sequence !== exploreSequence.current) return
      setExploreError(messageFor(error))
    } finally {
      if (sequence === exploreSequence.current) setIsLoadingMoreExplore(false)
    }
  }

  function openDetailsFromSearch(schemeId: string) {
    searchScrollRef.current = window.scrollY
    const returnUrl =
      route.kind === 'search'
        ? buildSearchUrl(searchQuery, searchCategoryKey, searchJurisdictionCode)
        : '/'
    schemeOriginRef.current = {
      kind: route.kind === 'search' ? 'search' : 'home',
      returnUrl,
    }
    navigate(buildSchemeUrl(schemeId))
  }

  function openDetailsFromExplore(schemeId: string) {
    exploreScrollRef.current = window.scrollY
    schemeOriginRef.current = {
      kind: 'explore',
      returnUrl: buildExploreUrl(exploreCategoryKey, exploreJurisdictionCode),
      categoryKey: exploreCategoryKey,
      jurisdictionCode: exploreJurisdictionCode,
    }
    navigate(buildSchemeUrl(schemeId))
  }

  function returnToOrigin() {
    detailsController.current?.abort()
    ++detailsSequence.current
    setDetailsError(null)
    setDetailsNotFound(false)
    setIsLoadingDetails(false)
    const origin = schemeOriginRef.current
    const restoreScrollY = origin.kind === 'explore' ? exploreScrollRef.current : searchScrollRef.current
    navigate(origin.returnUrl || '/explore', { restoreScrollY })
  }

  function goHome() {
    navigate('/')
  }

  function goSearch() {
    navigate(buildSearchUrl(searchQuery, searchCategoryKey, searchJurisdictionCode))
  }

  function goExplore(categoryKey: string | null = null, jurisdictionCode: string | null = null) {
    navigate(buildExploreUrl(categoryKey, jurisdictionCode))
  }

  function scrollToSection(sectionId: string, focusInputId?: string) {
    const performScroll = () => {
      const el = document.getElementById(sectionId)
      if (el && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' })
      }
      if (focusInputId) {
        const input = document.getElementById(focusInputId)
        input?.focus()
      }
    }
    if (route.kind !== 'home') {
      window.history.pushState(null, '', `/#${sectionId}`)
      setRoute({ kind: 'home' })
      requestAnimationFrame(() => requestAnimationFrame(performScroll))
      return
    }
    window.history.replaceState(null, '', `/#${sectionId}`)
    performScroll()
  }

  useEffect(() => {
    if (route.kind === 'home' && window.location.hash) {
      const targetId = window.location.hash.slice(1)
      if (targetId) {
        requestAnimationFrame(() => {
          const el = document.getElementById(targetId)
          if (el && typeof el.scrollIntoView === 'function') {
            el.scrollIntoView({ behavior: 'smooth', block: 'start' })
          }
        })
      }
    }
  }, [route.kind])

  function jurisdictionLabel(code: string | null): string | null {
    if (!code) return null
    if (code.toUpperCase() === 'CENTRAL') return t('explore.centralLabel')
    if (code.toUpperCase() === 'KA') return t('explore.karnatakaLabel')
    return code.toUpperCase()
  }

  function buildSchemeBreadcrumbs(): BreadcrumbItem[] {
    const origin = schemeOriginRef.current
    const schemeName = details?.name ?? t('schemeDetails.eyebrow')

    if (origin.kind === 'search') {
      return [
        { label: t('nav.home'), onClick: goHome },
        { label: t('nav.searchBreadcrumb'), onClick: goSearch },
        { label: schemeName },
      ]
    }

    const items: BreadcrumbItem[] = [
      { label: t('nav.home'), onClick: goHome },
      { label: t('nav.exploreBreadcrumb'), onClick: () => goExplore(null, null) },
    ]
    if (origin.categoryKey) {
      items.push({
        label: t(`categories.${origin.categoryKey}Label`),
        onClick: () => goExplore(origin.categoryKey, null),
      })
    } else if (origin.jurisdictionCode) {
      const jurLabel = jurisdictionLabel(origin.jurisdictionCode)
      if (jurLabel) {
        items.push({
          label: jurLabel,
          onClick: () => goExplore(null, origin.jurisdictionCode),
        })
      }
    }
    items.push({ label: schemeName })
    return items
  }

  return (
    <div className="app-shell" id="home">
      <Header
        backendStatus={backendStatus}
        onNavigateHome={goHome}
        onNavigateExplore={() => goExplore(null, null)}
        onNavigateSection={(id) => scrollToSection(id)}
        onGetStarted={() => scrollToSection('homepage-search', 'benefit-search')}
      />
      {researchMode && (
        <div role="status" className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-center text-xs font-medium text-amber-950">
          RESEARCH PREVIEW — Information collected from official government sources. Some records and policy interpretations are awaiting human review. This is not an official eligibility determination.
        </div>
      )}
      <main>
        {route.kind === 'scheme' ? (
          <section className="scheme-page-shell page-container" aria-label={t('schemeDetails.eyebrow')}>
            <SchemeDetails
              details={details}
              loading={isLoadingDetails}
              error={detailsError}
              notFound={detailsNotFound}
              breadcrumbItems={buildSchemeBreadcrumbs()}
              onBack={returnToOrigin}
              onGoHome={goHome}
              onGoDiscover={() => goExplore(null, null)}
              onBrowseAll={() => goExplore(null, null)}
            />
            {details && !isLoadingDetails && !detailsNotFound && (
              <EligibilityPanel
                schemeId={details.scheme_id}
                rules={details.eligibility_criteria ?? []}
                verificationStatus={details.verification_status}
                eligibilityEnabled={eligibilityEnabled}
              />
            )}
          </section>
        ) : route.kind === 'search' ? (
          <section className="discovery-section page-container" aria-label={t('nav.searchSchemes')}>
            <div className="page-top-nav">
              <div className="details-nav-actions">
                <button type="button" className="back-to-main-site" onClick={goHome}>
                  <Home size={16} aria-hidden="true" /> {t('nav.backToMainSite')}
                </button>
                <button
                  type="button"
                  className="back-to-main-site"
                  onClick={() => goExplore(exploreCategoryKey, exploreJurisdictionCode)}
                >
                  <Compass size={16} aria-hidden="true" /> {t('nav.exploreSchemes')}
                </button>
              </div>
              <Breadcrumb
                items={[
                  { label: t('nav.home'), onClick: goHome },
                  { label: t('nav.searchBreadcrumb') },
                ]}
              />
            </div>

            <div className="discovery-layout">
              <div className="discovery-intro">
                <span className="section-number">{t('searchPage.eyebrow')}</span>
                <h2>{t('searchPage.titleLine1')}<br /><em>{t('searchPage.titleEm')}</em></h2>
                <p>{t('searchPage.description')}</p>
              </div>
              <SearchPanel
                query={searchQuery}
                activeQuery={searchActiveFilters?.query ?? null}
                activeCategoryLabel={searchCategoryKey ? t(`categories.${searchCategoryKey}Label`) : null}
                loading={isSearching}
                error={searchError}
                onQueryChange={setSearchQuery}
                onSearch={submitTextSearch}
                onSelectSuggestion={selectSearchSuggestion}
                onClearQuery={clearSearchQueryFilter}
                onClearCategory={clearSearchCategoryFilter}
                onClearAll={clearAllSearchFilters}
              />
            </div>

            <div className="search-filter-strip" aria-label={t('explore.jurisdictionTitle')}>
              <span className="suggestions-label"><MapPin size={14} aria-hidden="true" /> {t('explore.jurisdictionLabel')}:</span>
              {[
                { code: null, label: t('explore.allJurisdictions') },
                { code: 'CENTRAL', label: t('explore.centralLabel') },
                { code: 'KA', label: t('explore.karnatakaLabel') },
              ].map((opt) => (
                <button
                  key={opt.code ?? 'all'}
                  type="button"
                  className={`suggestion-chip${searchJurisdictionCode === opt.code ? ' suggestion-chip--active' : ''}`}
                  onClick={() => selectSearchJurisdiction(opt.code)}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="category-heading" id="search-categories">
              <div><span className="eyebrow">{t('discovery.categoriesEyebrow')}</span><h2>{t('searchPage.filterByCategory')}</h2></div>
            </div>
            <CategoryGrid
              onSelect={searchByCategoryOnSearch}
              onClear={clearSearchCategoryFilter}
              selectedKey={searchCategoryKey}
            />

            {searchStarted && (
              <div className="discovery-output" id="results">
                <SchemeResults
                  items={searchResults}
                  loading={isSearching}
                  loadingMore={isLoadingMoreSearch}
                  hasMore={Boolean(searchNextCursor)}
                  activeQuery={searchActiveFilters?.query ?? null}
                  activeCategoryLabel={searchCategoryKey ? t(`categories.${searchCategoryKey}Label`) : null}
                  onClearFilters={clearAllSearchFilters}
                  onLoadMore={() => void loadMoreSearch()}
                  onSelect={(schemeId) => openDetailsFromSearch(schemeId)}
                />
              </div>
            )}
          </section>
        ) : route.kind === 'explore' ? (
          <section className="discovery-section page-container" aria-label={t('nav.exploreSchemes')}>
            <div className="page-top-nav">
              <div className="details-nav-actions">
                <button type="button" className="back-to-main-site" onClick={goHome}>
                  <Home size={16} aria-hidden="true" /> {t('nav.backToMainSite')}
                </button>
                <button type="button" className="back-to-main-site" onClick={goSearch}>
                  <Search size={16} aria-hidden="true" /> {t('nav.searchSchemes')}
                </button>
              </div>
              <Breadcrumb
                items={[
                  { label: t('nav.home'), onClick: goHome },
                  ...(exploreCategoryKey
                    ? [
                        { label: t('nav.exploreBreadcrumb'), onClick: () => goExplore(null, null) },
                        { label: t(`categories.${exploreCategoryKey}Label`) },
                      ]
                    : exploreJurisdictionCode
                      ? [
                          { label: t('nav.exploreBreadcrumb'), onClick: () => goExplore(null, null) },
                          { label: jurisdictionLabel(exploreJurisdictionCode) ?? exploreJurisdictionCode },
                        ]
                      : [{ label: t('nav.exploreBreadcrumb') }]),
                ]}
              />
            </div>

            {exploreCategoryKey ? (
              <div className="explore-hero-card">
                <div className="details-nav-actions" style={{ marginBottom: '0.75rem' }}>
                  <button type="button" className="back-to-results" onClick={() => goExplore(null, null)}>
                    <ArrowLeft size={15} aria-hidden="true" /> {t('explore.backToExplore')}
                  </button>
                </div>
                <span className="eyebrow">{t('explore.categoryPageEyebrow')}</span>
                <h2>{t(`categories.${exploreCategoryKey}Label`)}</h2>
                <p>{t(`categories.${exploreCategoryKey}Detail`)}</p>
                {!isExploring && (
                  <p className="category-page-count">
                    {exploreResults.length} {exploreResults.length === 1 ? t('schemes.countOne') : t('schemes.countMany')}
                  </p>
                )}
              </div>
            ) : (
              <>
                <div className="explore-hero-card">
                  <span className="eyebrow">{t('explore.eyebrow')}</span>
                  <h2>{t('explore.title')}</h2>
                  <p>{t('explore.description')}</p>
                </div>

                <div className="explore-jurisdiction-bar" aria-label={t('explore.jurisdictionTitle')}>
                  <span className="suggestions-label"><MapPin size={14} aria-hidden="true" /> {t('explore.jurisdictionLabel')}:</span>
                  <button
                    type="button"
                    className={`suggestion-chip${!exploreCategoryKey && !exploreJurisdictionCode ? ' suggestion-chip--active' : ''}`}
                    onClick={() => goExplore(null, null)}
                  >
                    {t('explore.allSchemes')}
                  </button>
                  <button
                    type="button"
                    className={`suggestion-chip${exploreJurisdictionCode?.toUpperCase() === 'CENTRAL' ? ' suggestion-chip--active' : ''}`}
                    onClick={() => goExplore(null, 'CENTRAL')}
                  >
                    {t('explore.centralLabel')}
                  </button>
                  <button
                    type="button"
                    className={`suggestion-chip${exploreJurisdictionCode?.toUpperCase() === 'KA' ? ' suggestion-chip--active' : ''}`}
                    onClick={() => goExplore(null, 'KA')}
                  >
                    {t('explore.karnatakaLabel')}
                  </button>
                </div>

                <div className="category-heading" id="categories">
                  <div><span className="eyebrow">{t('discovery.categoriesEyebrow')}</span><h2>{t('discovery.categoriesTitle')}</h2></div>
                  <p>{t('discovery.categoriesSubtitle')}</p>
                </div>
                <CategoryGrid
                  onSelect={(_, key) => goExplore(key ?? null, null)}
                  onClear={() => goExplore(null, null)}
                  selectedKey={exploreCategoryKey}
                  counts={exploreCounts}
                />
              </>
            )}

            <div className="discovery-output" id="results">
              {exploreError && <p className="discovery-error" role="alert">{exploreError}</p>}
              <SchemeResults
                items={exploreResults}
                loading={isExploring}
                loadingMore={isLoadingMoreExplore}
                hasMore={Boolean(exploreNextCursor)}
                activeCategoryLabel={
                  exploreCategoryKey
                    ? t(`categories.${exploreCategoryKey}Label`)
                    : jurisdictionLabel(exploreJurisdictionCode)
                }
                onClearFilters={() => goExplore(null, null)}
                onLoadMore={() => void loadMoreExplore()}
                onSelect={(schemeId) => openDetailsFromExplore(schemeId)}
              />
            </div>
          </section>
        ) : (
          <>
            <div className="home-breadcrumb-bar page-container">
              <Breadcrumb items={[{ label: t('nav.home') }]} />
            </div>
            <section className="hero-section" id="discover">
              <div className="hero-wash" aria-hidden="true" />
              <div className="hero-content page-container">
                <div className="hero-copy">
                  <div className="hero-kicker"><span className="kicker-line" /> {t('hero.kicker')}</div>
                  <h1>{t('hero.titleLine1')}<br />{t('hero.titleLine2')} <em>{t('hero.titleEm')}</em></h1>
                  <p className="hero-description">{t('hero.description')}</p>
                  <div className="hero-dual-actions">
                    <button
                      type="button"
                      className="hero-action-primary"
                      onClick={() => scrollToSection('homepage-search', 'benefit-search')}
                    >
                      <Search size={16} aria-hidden="true" /> {t('nav.searchSchemes')}
                    </button>
                    <button type="button" className="hero-action-secondary" onClick={() => goExplore(null, null)}>
                      <Compass size={16} aria-hidden="true" /> {t('nav.exploreSchemes')}
                    </button>
                  </div>
                </div>
                <div className="hero-art" aria-hidden="true">
                  <div className="sun-disc" />
                  <div className="art-orbit art-orbit--one" /><div className="art-orbit art-orbit--two" />
                  <div className="art-bridge"><div className="bridge-top" /><div className="bridge-arch" /><div className="bridge-pier bridge-pier--left" /><div className="bridge-pier bridge-pier--right" /><div className="bridge-base" /></div>
                  <div className="art-leaf art-leaf--one" /><div className="art-leaf art-leaf--two" />
                  <div className="art-stamp"><span>01</span><small>ONE<br />CLEAR<br />START</small></div>
                  <div className="art-caption">{t('hero.artCaption')}</div>
                </div>
                <div className="hero-vertical-note">PUBLIC SERVICES · MADE HUMAN</div>
              </div>
              <div className="hero-bottom page-container"><span><LockKeyhole size={14} /> {t('hero.privacyNote')}</span><span>{t('hero.builtForBharat')} <i>✳</i></span></div>
            </section>

            <section className="discovery-section page-container" aria-label="Start discovering benefits">
              <div className="discovery-layout home-search-section" id="homepage-search">
                <div className="discovery-intro">
                  <span className="section-number">{t('discovery.eyebrow')}</span>
                  <h2>{t('discovery.searchPromptTitle')}</h2>
                  <p>{t('discovery.description')}</p>
                </div>
                <SearchPanel
                  query={searchQuery}
                  activeQuery={searchActiveFilters?.query ?? null}
                  activeCategoryLabel={searchCategoryKey ? t(`categories.${searchCategoryKey}Label`) : null}
                  loading={isSearching}
                  error={searchError}
                  onQueryChange={setSearchQuery}
                  onSearch={submitTextSearch}
                  onSelectSuggestion={selectSearchSuggestion}
                  onClearQuery={clearSearchQueryFilter}
                  onClearCategory={clearSearchCategoryFilter}
                  onClearAll={clearAllSearchFilters}
                  onExplore={() => goExplore(null, null)}
                />
              </div>
              {searchStarted && (
                <div className="discovery-output home-search-results" id="results">
                  <SchemeResults
                    items={searchResults}
                    loading={isSearching}
                    loadingMore={isLoadingMoreSearch}
                    hasMore={Boolean(searchNextCursor)}
                    activeQuery={searchActiveFilters?.query ?? null}
                    activeCategoryLabel={searchCategoryKey ? t(`categories.${searchCategoryKey}Label`) : null}
                    onClearFilters={clearAllSearchFilters}
                    onLoadMore={() => void loadMoreSearch()}
                    onSelect={(schemeId) => openDetailsFromSearch(schemeId)}
                  />
                </div>
              )}
              <div className="home-explore-divider" />
              <div className="category-heading" id="categories">
                <div>
                  <span className="eyebrow">{t('discovery.categoriesEyebrow')}</span>
                  <h2>{t('discovery.categoriesTitle')}</h2>
                </div>
                <p>{t('discovery.explorePromptSubtitle')}</p>
              </div>
              <CategoryGrid
                onSelect={(_, key) => goExplore(key ?? null, null)}
              />
            </section>

            <section className="how-section" id="how-it-works">
              <div className="page-container how-inner">
                <div className="how-heading">
                  <span className="eyebrow">{t('how.eyebrow')}</span>
                  <h2>{t('how.title')}</h2>
                  <p>{t('how.description')}</p>
                </div>
                <div className="steps-list">
                  <article className="step-item"><span className="step-count">01</span><div><h3>{t('how.step1Title')}</h3><p>{t('how.step1Desc')}</p></div><span className="step-icon"><Search size={19} /></span></article>
                  <article className="step-item"><span className="step-count">02</span><div><h3>{t('how.step2Title')}</h3><p>{t('how.step2Desc')}</p></div><span className="step-icon"><Sparkles size={19} /></span></article>
                  <article className="step-item"><span className="step-count">03</span><div><h3>{t('how.step3Title')}</h3><p>{t('how.step3Desc')}</p></div><span className="step-icon"><Check size={19} /></span></article>
                  <article className="step-item"><span className="step-count">04</span><div><h3>{t('how.step4Title')}</h3><p>{t('how.step4Desc')}</p></div><span className="step-icon"><Globe2 size={19} /></span></article>
                  <div className="planned-callout"><span className="callout-spark">✳</span><p>{t('how.callout')}<br /><strong>{t('how.calloutStrong')}</strong></p><span className="callout-arrow"><ArrowRight size={17} /></span></div>
                </div>
              </div>
            </section>

            <section className="about-editorial-section" id="about" aria-labelledby="about-title">
              <div className="page-container about-editorial-inner">
                <div className="about-editorial-intro">
                  <span className="eyebrow">{t('about.eyebrow')}</span>
                  <h2 id="about-title">{t('about.title')}</h2>
                  <p className="about-editorial-lead">{t('about.lead')}</p>
                  <p className="about-editorial-desc">{t('about.description')}</p>
                  <p className="about-editorial-disclaimer">{t('about.disclaimer')}</p>
                </div>
                <div className="about-principles-grid">
                  <article className="about-principle">
                    <span className="about-principle-num">01</span>
                    <h3>{t('about.principle1Title')}</h3>
                    <p>{t('about.principle1Desc')}</p>
                  </article>
                  <article className="about-principle">
                    <span className="about-principle-num">02</span>
                    <h3>{t('about.principle2Title')}</h3>
                    <p>{t('about.principle2Desc')}</p>
                  </article>
                  <article className="about-principle">
                    <span className="about-principle-num">03</span>
                    <h3>{t('about.principle3Title')}</h3>
                    <p>{t('about.principle3Desc')}</p>
                  </article>
                  <article className="about-principle">
                    <span className="about-principle-num">04</span>
                    <h3>{t('about.principle4Title')}</h3>
                    <p>{t('about.principle4Desc')}</p>
                  </article>
                </div>
              </div>
            </section>

            <section className="language-section page-container" aria-labelledby="language-title">
              <div className="language-copy"><span className="eyebrow">{t('languageSection.eyebrow')}</span><h2 id="language-title">{t('languageSection.titleLine1')}<br /><em>{t('languageSection.titleEm')}</em></h2><p>{t('languageSection.description')}</p></div>
              <div className="language-panel">
                <label htmlFor="language-select"><Globe2 size={17} /> {t('languageSection.selectLabel')}</label>
                <select id="language-select" value={i18n.language} onChange={(event) => void i18n.changeLanguage(event.target.value)}>
                  {SUPPORTED_LANGUAGES.map((item) => <option value={item.code} key={item.code}>{item.label}</option>)}
                </select>
                <div className="language-availability"><span className="language-live-dot" /> {t('languageSection.interfaceAvailable')}</div>
                <p className="language-note">{t('languageSection.dynamicNote')}</p>
                <p className="language-note">{t('languageSection.voiceNote')}</p>
              </div>
            </section>
            <section className="page-container" aria-label="Assistant and governance tools" style={{ paddingBottom: '2rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem' }}>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setShowAssistant((prev) => !prev)}
                >
                  {showAssistant ? t('tools.hideAssistant') : t('tools.openAssistant')}
                </button>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={() => setShowGovernance((prev) => !prev)}
                >
                  {showGovernance ? t('tools.hideGovernance') : t('tools.openGovernance')}
                </button>
              </div>
              {showAssistant && <AssistantPanel initialSchemeId={details?.scheme_id ?? ''} />}
              {showGovernance && <AdminGovernancePanel />}
            </section>
          </>
        )}
      </main>
      <Footer backendStatus={backendStatus} />
    </div>
  )
}
