import { ArrowRight, ChevronDown, RotateCcw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { SchemeCategory, SchemeSearchItem } from '../../types/schemes'

interface SchemeResultsProps {
  items: SchemeSearchItem[]
  loading: boolean
  loadingMore: boolean
  hasMore: boolean
  activeQuery?: string | null
  activeCategoryLabel?: string | null
  onClearFilters?: () => void
  onLoadMore: () => void
  onSelect: (schemeId: string) => void
}

const schemeStatusKeys: Record<SchemeSearchItem['verification_status'], string> = {
  reviewed: 'schemes.statusReviewed',
  unverified: 'schemes.statusUnverified',
  in_review: 'schemes.statusInReview',
  needs_update: 'schemes.statusNeedsUpdate',
  conflicting: 'schemes.statusConflicting',
}

const sourceStatusKeys: Record<SchemeSearchItem['sources'][number]['verification_status'], string> = {
  verified: 'schemes.sourceVerified',
  unverified: 'schemes.sourceUnverified',
  unavailable: 'schemes.sourceUnavailable',
  superseded: 'schemes.sourceSuperseded',
  conflicting: 'schemes.sourceConflicting',
}

const categoryLabelKeys: Record<SchemeCategory, string> = {
  agriculture: 'categories.agricultureLabel',
  education: 'categories.educationLabel',
  employment: 'categories.employmentLabel',
  health: 'categories.healthcareLabel',
  housing: 'categories.housingLabel',
  social_security: 'schemes.categorySocialSecurity',
  food_security: 'categories.foodSecurityLabel',
  pension: 'categories.pensionLabel',
  women_and_child: 'categories.womenLabel',
  financial_inclusion: 'categories.financialLabel',
  entrepreneurship: 'categories.entrepreneurshipLabel',
  skill_development: 'categories.entrepreneurshipLabel',
  disability: 'schemes.categoryDisability',
  rural_development: 'schemes.categoryRural',
  other: 'schemes.categoryOther',
}

const jurisdictionLevelKeys: Record<SchemeSearchItem['jurisdiction']['level'], string> = {
  central: 'schemes.levelCentral',
  state: 'schemes.levelState',
  union_territory: 'schemes.levelUT',
}

export function SchemeResults({
  items,
  loading,
  loadingMore,
  hasMore,
  activeQuery = null,
  activeCategoryLabel = null,
  onClearFilters,
  onLoadMore,
  onSelect,
}: SchemeResultsProps) {
  const { t } = useTranslation()

  if (!loading && items.length === 0) {
    const hasFilter = Boolean(activeQuery || activeCategoryLabel)
    return (
      <section className="scheme-results" aria-labelledby="results-title" aria-live="polite">
        <h2 id="results-title">{t('schemes.resultsTitle')}</h2>
        <div className="discovery-empty">
          <h3>{hasFilter ? t('schemes.emptyFilteredTitle') : t('schemes.emptyTitle')}</h3>
          <p>
            {activeCategoryLabel && !activeQuery
              ? t('schemes.emptyCategoryDesc', { category: activeCategoryLabel })
              : t('schemes.emptyDesc')}
          </p>
          {hasFilter && onClearFilters && (
            <button type="button" className="secondary-button empty-reset-btn" onClick={onClearFilters}>
              <RotateCcw size={15} aria-hidden="true" /> {t('schemes.showAllSchemes')}
            </button>
          )}
        </div>
      </section>
    )
  }

  return (
    <section className="scheme-results" aria-labelledby="results-title" aria-live="polite">
      <div className="scheme-results-heading">
        <div>
          <span className="eyebrow">{t('schemes.catalogEyebrow')}</span>
          <h2 id="results-title">{t('schemes.schemesToExplore')}</h2>
        </div>
        <span className="results-count">{items.length} {items.length === 1 ? t('schemes.countOne') : t('schemes.countMany')}</span>
      </div>
      {loading && <p className="form-message" role="status">{t('schemes.searching')}</p>}
      <div className="scheme-card-list">
        {items.map((item) => (
          <button className="scheme-card" type="button" key={item.scheme_id} onClick={() => onSelect(item.scheme_id)}>
            <span className="scheme-card-topline">
              <span className={`status-badge status-badge--${item.verification_status}`}>
                {t(schemeStatusKeys[item.verification_status])}
              </span>
              <span className="scheme-card-cta">
                {t('schemes.viewDetails')} <ArrowRight size={15} aria-hidden="true" />
              </span>
            </span>
            <span className="scheme-card-title">{item.name}</span>
            {item.official_name && <span className="scheme-card-official">{item.official_name}</span>}
            <span className="scheme-card-jurisdiction">
              {t(jurisdictionLevelKeys[item.jurisdiction.level])} · {item.jurisdiction.name}
              {item.jurisdiction.state_or_ut_code ? ` (${item.jurisdiction.state_or_ut_code})` : ''}
            </span>
            <span className="scheme-card-summary">{item.summary}</span>
            <span className="scheme-card-tags">
              {item.categories.map((category) => (
                <span className="scheme-tag" key={category}>
                  {t(categoryLabelKeys[category] ?? 'schemes.categoryOther')}
                </span>
              ))}
            </span>
            <span className="scheme-source-summary">
              {item.sources.length > 0
                ? `${item.sources.length} ${item.sources.length === 1 ? t('schemes.sourceCountOne') : t('schemes.sourceCountMany')}`
                : t('schemes.noSources')}
              {item.sources.map((source) => (
                <span className={`source-indicator source-indicator--${source.verification_status}`} key={source.source_id}>
                  {t(sourceStatusKeys[source.verification_status])}
                </span>
              ))}
              {item.missing_source_ids.length > 0 && (
                <span className="source-indicator source-indicator--missing">{item.missing_source_ids.length} {t('schemes.missingCount')}</span>
              )}
            </span>
          </button>
        ))}
      </div>
      {hasMore && (
        <button className="load-more-button" type="button" onClick={onLoadMore} disabled={loadingMore}>
          {loadingMore ? t('schemes.loadingMore') : t('schemes.loadMore')} <ChevronDown size={16} aria-hidden="true" />
        </button>
      )}
      <p className="results-disclaimer">{t('schemes.disclaimer')}</p>
    </section>
  )
}
