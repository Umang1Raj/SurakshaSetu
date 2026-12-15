import { ArrowRight, Compass, RotateCcw, Search, SlidersHorizontal, X } from 'lucide-react'
import { type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

interface SearchPanelProps {
  query: string
  activeQuery?: string | null
  activeCategoryLabel?: string | null
  loading: boolean
  error: string | null
  onQueryChange: (query: string) => void
  onSearch: (query: string) => void
  onSelectSuggestion?: (query: string) => void
  onClearQuery?: () => void
  onClearCategory?: () => void
  onClearAll?: () => void
  onExplore?: () => void
}

const SUGGESTION_KEYS = [
  'discovery.suggestionGas',
  'discovery.suggestionBus',
  'discovery.suggestionRation',
  'discovery.suggestionHealth',
] as const

export function SearchPanel({
  query,
  activeQuery = null,
  activeCategoryLabel = null,
  loading,
  error,
  onQueryChange,
  onSearch,
  onSelectSuggestion,
  onClearQuery,
  onClearCategory,
  onClearAll,
  onExplore,
}: SearchPanelProps) {
  const { t } = useTranslation()

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSearch(query.trim())
  }

  const hasActiveFilters = Boolean(activeQuery || activeCategoryLabel)

  return (
    <section className="search-card" aria-labelledby="search-title">
      <div className="search-card-heading">
        <div>
          <span className="eyebrow">{t('discovery.searchEyebrow')}</span>
          <h2 id="search-title">{t('discovery.searchTitle')}</h2>
        </div>
        <span className="search-index">01 <span>/ 03</span></span>
      </div>
      <form className="search-form" onSubmit={submitSearch}>
        <label className="sr-only" htmlFor="benefit-search">{t('discovery.searchInputLabel')}</label>
        <Search aria-hidden="true" className="search-icon" size={20} />
        <input
          id="benefit-search"
          value={query}
          onChange={(event) => onQueryChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }
          }}
          placeholder={t('discovery.searchPlaceholder')}
        />
        {query.trim().length > 0 && (
          <button
            type="button"
            className="search-clear-input"
            onClick={() => {
              onQueryChange('')
              onClearQuery?.()
            }}
            aria-label={t('discovery.clearQueryAria')}
            disabled={loading}
          >
            <X size={16} aria-hidden="true" />
          </button>
        )}
        <button className="search-submit" type="submit" disabled={loading}>
          {loading ? t('discovery.searchingButton') : t('discovery.searchSubmitButton')} <ArrowRight size={17} aria-hidden="true" />
        </button>
        {onExplore && (
          <button
            className="search-explore-btn"
            type="button"
            onClick={onExplore}
          >
            <Compass size={15} aria-hidden="true" /> {t('nav.exploreBreadcrumb')}
          </button>
        )}
      </form>

      <div className="search-suggestions" aria-label={t('discovery.suggestionsLabel')}>
        <span className="suggestions-label">{t('discovery.suggestionsLabel')}:</span>
        {SUGGESTION_KEYS.map((key) => {
          const suggestionText = t(key)
          return (
            <button
              key={key}
              type="button"
              className="suggestion-chip"
              disabled={loading}
              onClick={() => (onSelectSuggestion ? onSelectSuggestion(suggestionText) : onSearch(suggestionText))}
            >
              {suggestionText}
            </button>
          )
        })}
      </div>

      {hasActiveFilters && (
        <div className="active-filters-bar" role="region" aria-label={t('discovery.activeFiltersLabel')}>
          <span className="active-filters-title">{t('discovery.activeFiltersLabel')}:</span>
          {activeQuery && (
            <span className="active-filter-chip">
              <span>{t('discovery.queryChip')}: <strong>{activeQuery}</strong></span>
              {onClearQuery && (
                <button type="button" onClick={onClearQuery} aria-label={t('discovery.removeQueryAria')} disabled={loading}>
                  <X size={13} aria-hidden="true" />
                </button>
              )}
            </span>
          )}
          {activeCategoryLabel && (
            <span className="active-filter-chip">
              <span>{t('discovery.categoryChip')}: <strong>{activeCategoryLabel}</strong></span>
              {onClearCategory && (
                <button type="button" onClick={onClearCategory} aria-label={t('discovery.removeCategoryAria')} disabled={loading}>
                  <X size={13} aria-hidden="true" />
                </button>
              )}
            </span>
          )}
          {onClearAll && (
            <button type="button" className="clear-all-btn" onClick={onClearAll} disabled={loading}>
              <RotateCcw size={13} aria-hidden="true" /> {t('discovery.clearAll')}
            </button>
          )}
        </div>
      )}

      <div className="search-footnote">
        <span><SlidersHorizontal size={14} aria-hidden="true" /> {t('discovery.searchNote')}</span>
        <span className="search-privacy-note">{t('discovery.searchPrivacy')}</span>
      </div>
      {loading && <p className="form-message" role="status">{t('discovery.searchingStatus')}</p>}
      {error && <p className="discovery-error" role="alert">{error}</p>}
    </section>
  )
}
