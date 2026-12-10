import { ArrowRight, ChevronDown } from 'lucide-react'
import type { SchemeSearchItem } from '../../types/schemes'

interface SchemeResultsProps {
  items: SchemeSearchItem[]
  loading: boolean
  loadingMore: boolean
  hasMore: boolean
  onLoadMore: () => void
  onSelect: (schemeId: string) => void
}

const schemeStatusLabels: Record<SchemeSearchItem['verification_status'], string> = {
  reviewed: 'Reviewed',
  unverified: 'Unverified',
  in_review: 'In review',
  needs_update: 'Needs update',
  conflicting: 'Conflicting',
}

const sourceStatusLabels: Record<SchemeSearchItem['sources'][number]['verification_status'], string> = {
  verified: 'Verified source',
  unverified: 'Unverified source',
  unavailable: 'Unavailable source',
  superseded: 'Superseded source',
  conflicting: 'Conflicting source',
}

export function SchemeResults({ items, loading, loadingMore, hasMore, onLoadMore, onSelect }: SchemeResultsProps) {
  if (!loading && items.length === 0) {
    return (
      <section className="scheme-results" aria-labelledby="results-title" aria-live="polite">
        <h2 id="results-title">Scheme results</h2>
        <div className="discovery-empty">
          <h3>No schemes found</h3>
          <p>Try another search or browse a different category.</p>
        </div>
      </section>
    )
  }

  return (
    <section className="scheme-results" aria-labelledby="results-title" aria-live="polite">
      <div className="scheme-results-heading">
        <div>
          <span className="eyebrow">CATALOG RESULTS</span>
          <h2 id="results-title">Schemes to explore</h2>
        </div>
        <span className="results-count">{items.length} {items.length === 1 ? 'scheme' : 'schemes'}</span>
      </div>
      {loading && <p className="form-message" role="status">Searching the scheme catalog…</p>}
      <div className="scheme-card-list">
        {items.map((item) => (
          <button className="scheme-card" type="button" key={item.scheme_id} onClick={() => onSelect(item.scheme_id)}>
            <span className="scheme-card-topline">
              <span className={`status-badge status-badge--${item.verification_status}`}>
                {schemeStatusLabels[item.verification_status]}
              </span>
              <ArrowRight size={17} aria-hidden="true" />
            </span>
            <span className="scheme-card-title">{item.name}</span>
            {item.official_name && <span className="scheme-card-official">{item.official_name}</span>}
            <span className="scheme-card-jurisdiction">{item.jurisdiction.name} · {item.jurisdiction.level.replace('_', ' ')}</span>
            <span className="scheme-card-summary">{item.summary}</span>
            <span className="scheme-card-tags">
              {item.categories.map((category) => <span className="scheme-tag" key={category}>{category.replaceAll('_', ' ')}</span>)}
            </span>
            <span className="scheme-source-summary">
              {item.sources.length > 0
                ? `${item.sources.length} ${item.sources.length === 1 ? 'source' : 'sources'}`
                : 'No available sources'}
              {item.sources.map((source) => (
                <span className={`source-indicator source-indicator--${source.verification_status}`} key={source.source_id}>
                  {sourceStatusLabels[source.verification_status]}
                </span>
              ))}
              {item.missing_source_ids.length > 0 && (
                <span className="source-indicator source-indicator--missing">{item.missing_source_ids.length} missing</span>
              )}
            </span>
          </button>
        ))}
      </div>
      {hasMore && (
        <button className="load-more-button" type="button" onClick={onLoadMore} disabled={loadingMore}>
          {loadingMore ? 'Loading more…' : 'Load more'} <ChevronDown size={16} aria-hidden="true" />
        </button>
      )}
      <p className="results-disclaimer">These records are for information only. They do not determine whether you qualify for a scheme.</p>
    </section>
  )
}
