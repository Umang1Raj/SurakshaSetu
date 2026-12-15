import { ArrowLeft, ArrowUpRight, ChevronDown, ExternalLink, Home, Info } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Breadcrumb, type BreadcrumbItem } from '../common/Breadcrumb'
import type { SchemeDetails as SchemeDetailsData, SourceType } from '../../types/schemes'

interface SchemeDetailsProps {
  details: SchemeDetailsData | null
  loading: boolean
  error: string | null
  notFound?: boolean
  breadcrumbItems?: BreadcrumbItem[]
  onBack: () => void
  onGoHome?: () => void
  onGoDiscover?: () => void
  onBrowseAll?: () => void
}

const schemeStatusKeys: Record<SchemeDetailsData['verification_status'], string> = {
  reviewed: 'schemes.statusReviewed',
  unverified: 'schemes.statusUnverified',
  in_review: 'schemes.statusInReview',
  needs_update: 'schemes.statusNeedsUpdate',
  conflicting: 'schemes.statusConflicting',
}

const PRIMARY_SOURCE_TYPES = new Set<SourceType>(['scheme_guideline', 'government_order'])

function showDate(value: string | null): string | null {
  if (!value) return null
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? null : new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeZone: 'UTC' }).format(parsed)
}

function showValidityDate(value: string | null | undefined): string | null {
  if (!value) return null
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  if (year < 1 || month < 1 || month > 12) return null
  const leapYear = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0)
  const daysInMonth = [31, leapYear ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1]
  if (day < 1 || day > daysInMonth) return null

  const parsed = new Date(0)
  parsed.setUTCFullYear(year, month - 1, day)
  parsed.setUTCHours(0, 0, 0, 0)
  return new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeZone: 'UTC' }).format(parsed)
}

function showValue(value: unknown, notSpecifiedLabel: string): string {
  if (typeof value === 'string') return value
  if (value === null) return notSpecifiedLabel
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value)
}

export function SchemeDetails({
  details,
  loading,
  error,
  notFound = false,
  breadcrumbItems,
  onBack,
  onGoHome,
  onGoDiscover,
  onBrowseAll,
}: SchemeDetailsProps) {
  const { t, i18n } = useTranslation()
  const effectiveFrom = showValidityDate(details?.validity.effective_from)
  const effectiveUntil = showValidityDate(details?.validity.effective_until)
  const lastApplicationDate = showValidityDate(details?.validity.last_application_date)
  const hasValidityDates = Boolean(effectiveFrom || effectiveUntil || lastApplicationDate)

  const departments = details
    ? Array.from(new Set(details.sources.map((s) => s.publisher).filter(Boolean)))
    : []

  const latestChecked = details
    ? details.sources
        .map((s) => s.last_checked_at)
        .filter((d): d is string => Boolean(d))
        .sort()
        .at(-1) ?? null
    : null

  const hasSummaryOnlySources = Boolean(
    details && details.sources.length > 0 && details.sources.every((s) => !PRIMARY_SOURCE_TYPES.has(s.source_type)),
  )

  const tocItems = [
    { id: 'detail-department', label: t('schemeDetails.departmentHeading') },
    { id: 'detail-intended-for', label: t('schemeDetails.intendedForHeading') },
    { id: 'detail-benefits', label: t('schemeDetails.benefits') },
    { id: 'detail-eligibility-criteria', label: t('schemeDetails.eligibilityCriteria') },
    { id: 'detail-required-documents', label: t('schemeDetails.requiredDocuments') },
    { id: 'detail-application-process', label: t('schemeDetails.applicationProcess') },
    { id: 'detail-official-portal', label: t('schemeDetails.officialPortalHeading') },
    { id: 'detail-official-sources', label: t('schemeDetails.officialSources') },
    { id: 'detail-validity', label: t('schemeDetails.validity') },
    { id: 'detail-review-status', label: t('schemeDetails.reviewStatusHeading') },
    { id: 'detail-unresolved-questions', label: t('schemeDetails.unresolvedHeading') },
  ]

  return (
    <section className="scheme-details scheme-details-page" aria-labelledby="scheme-details-title" aria-live="polite">
      <div className="details-top-nav">
        <div className="details-nav-actions">
          <button className="back-to-results" type="button" onClick={onBack}>
            <ArrowLeft size={16} aria-hidden="true" /> {t('schemeDetails.backToResults')}
          </button>
          {onGoHome && (
            <button className="back-to-main-site" type="button" onClick={onGoHome}>
              <Home size={16} aria-hidden="true" /> {t('nav.backToMainSite')}
            </button>
          )}
        </div>
        <Breadcrumb
          items={
            breadcrumbItems ?? [
              { label: t('nav.home'), onClick: onGoHome },
              { label: t('nav.discoverBreadcrumb'), onClick: onGoDiscover ?? onBack },
              { label: details?.name ?? t('schemeDetails.eyebrow') },
            ]
          }
        />
      </div>

      {!details && <h2 className="sr-only" id="scheme-details-title">{t('schemeDetails.eyebrow')}</h2>}
      {loading && <p className="form-message" role="status">{t('schemeDetails.loading')}</p>}

      {!loading && notFound && (
        <div className="discovery-empty" role="alert">
          <h3>{t('schemeDetails.notFoundTitle')}</h3>
          <p>{error || t('schemeDetails.notFoundDesc')}</p>
          <div className="details-not-found-actions">
            <button type="button" className="secondary-button" onClick={onBrowseAll ?? onBack}>
              {t('schemeDetails.browseAllSchemes')}
            </button>
            {onGoHome && (
              <button type="button" className="secondary-button" onClick={onGoHome}>
                <Home size={15} aria-hidden="true" /> {t('nav.backToMainSite')}
              </button>
            )}
          </div>
        </div>
      )}

      {!loading && !notFound && error && <p className="discovery-error" role="alert">{error}</p>}

      {details && !loading && (
        <div className="details-layout">
          <aside className="details-sidebar" aria-label={t('schemeDetails.sectionNavAria')}>
            <div className="details-toc-card">
              <span className="eyebrow">{t('schemeDetails.sectionNavTitle')}</span>
              <nav>
                <ul className="details-toc-list">
                  {tocItems.map((item) => (
                    <li key={item.id}>
                      <a href={`#${item.id}`}>{item.label}</a>
                    </li>
                  ))}
                </ul>
              </nav>
            </div>
          </aside>

          <div className="details-main-column">
            {i18n.language !== 'en' && (
              <div className="missing-reference" role="note">
                {t('schemeDetails.dynamicTranslationNotice')}
              </div>
            )}

            {/* 1. Scheme overview */}
            <header className="details-header">
              <span className="eyebrow">{t('schemeDetails.overviewHeading')}</span>
              <h2 id="scheme-details-title">{details.name}</h2>
              {details.official_name && <p className="details-official-name">{details.official_name}</p>}
              <p className="scheme-card-jurisdiction">{details.jurisdiction.name} · {details.jurisdiction.level.replace('_', ' ')}</p>
              <span className={`status-badge status-badge--${details.verification_status}`}>
                {t(schemeStatusKeys[details.verification_status])}
              </span>
              <p className="details-summary">{details.summary}</p>
              <div className="scheme-card-tags">
                {details.categories.map((category) => <span className="scheme-tag" key={category}>{category.replaceAll('_', ' ')}</span>)}
              </div>
            </header>

            {/* 2. Implementing government department / authority */}
            <DetailSection sectionId="department" title={t('schemeDetails.departmentHeading')}>
              {departments.length === 0 ? (
                <p className="detail-empty">{t('schemeDetails.notEstablished')}</p>
              ) : (
                <ul className="detail-list">
                  {departments.map((dept) => <li key={dept}><strong>{dept}</strong></li>)}
                </ul>
              )}
            </DetailSection>

            {/* 3. Who the scheme is intended for */}
            <DetailSection sectionId="intended-for" title={t('schemeDetails.intendedForHeading')}>
              {details.eligibility_criteria.length > 0 ? (
                <p>{t('schemeDetails.intendedForEstablished', { count: details.eligibility_criteria.length })}</p>
              ) : (
                <p className="detail-empty">{t('schemeDetails.intendedForNotEstablished')}</p>
              )}
            </DetailSection>

            {/* 4. Benefits */}
            <DetailSection sectionId="benefits" title={t('schemeDetails.benefits')}>
              {details.benefits.length === 0 ? <p className="detail-empty">{t('schemeDetails.noBenefits')}</p> : (
                <ul className="detail-list">
                  {details.benefits.map((benefit, index) => (
                    <li key={`${benefit.description}-${index}`}>
                      <strong>{benefit.description}</strong>
                      {(benefit.amount !== null || benefit.frequency) && (
                        <p>{benefit.amount !== null ? `${benefit.amount}${benefit.currency ? ` ${benefit.currency}` : ''}` : ''}{benefit.frequency ? ` · ${benefit.frequency}` : ''}</p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </DetailSection>

            {/* 5. Eligibility information */}
            <DetailSection sectionId="eligibility-criteria" title={t('schemeDetails.eligibilityCriteria')}>
              <p className="detail-caveat">{t('schemeDetails.criteriaCaveat')}</p>
              {details.eligibility_criteria.length === 0 ? <p className="detail-empty">{t('schemeDetails.noCriteria')}</p> : (
                <ul className="detail-list">
                  {details.eligibility_criteria.map((criterion) => (
                    <li key={criterion.rule_id}>
                      <strong>{criterion.description}</strong>
                      <dl className="detail-fields">
                        <div><dt>{t('schemeDetails.field')}</dt><dd>{criterion.field} ({criterion.field_type})</dd></div>
                        <div><dt>{t('schemeDetails.rule')}</dt><dd>{criterion.operator}: {showValue(criterion.expected_value, t('schemeDetails.notSpecified'))}</dd></div>
                        <div><dt>{t('schemeDetails.evaluationSupport')}</dt><dd>{criterion.evaluation_support.replaceAll('_', ' ')}</dd></div>
                        <div><dt>{t('schemeDetails.verification')}</dt><dd>{criterion.verification_status.replaceAll('_', ' ')}</dd></div>
                        {(criterion.effective_from || criterion.effective_until) && (
                          <div><dt>{t('schemeDetails.effectiveDates')}</dt><dd>{showDate(criterion.effective_from) ?? '—'} {t('schemeDetails.to')} {showDate(criterion.effective_until) ?? '—'}</dd></div>
                        )}
                      </dl>
                    </li>
                  ))}
                </ul>
              )}
            </DetailSection>

            {/* 6. Required documents */}
            <DetailSection sectionId="required-documents" title={t('schemeDetails.requiredDocuments')}>
              {details.required_documents.length === 0 ? <p className="detail-empty">{t('schemeDetails.noDocuments')}</p> : (
                <ul className="detail-list">
                  {details.required_documents.map((document, index) => (
                    <li key={`${document.name}-${index}`}>
                      <strong>{document.name}</strong>
                      <p>{document.requirement_type}{document.notes ? ` · ${document.notes}` : ''}</p>
                    </li>
                  ))}
                </ul>
              )}
            </DetailSection>

            {/* 7. Application process */}
            <DetailSection sectionId="application-process" title={t('schemeDetails.applicationProcess')}>
              {details.application_steps.length === 0 ? <p className="detail-empty">{t('schemeDetails.noSteps')}</p> : (
                <ol className="detail-list application-steps">
                  {[...details.application_steps].sort((a, b) => a.step_number - b.step_number).map((step) => (
                    <li key={step.step_number}>
                      <strong>{t('schemeDetails.step')} {step.step_number}</strong><p>{step.instruction}</p>
                      {step.url && <a className="official-link" href={step.url} target="_blank" rel="noopener noreferrer">{t('schemeDetails.openApplicationLink')} <ArrowUpRight size={14} aria-hidden="true" /></a>}
                    </li>
                  ))}
                </ol>
              )}
            </DetailSection>

            {/* 8. Official application portal */}
            <DetailSection sectionId="official-portal" title={t('schemeDetails.officialPortalHeading')}>
              {details.official_portal_url ? (
                <a className="official-link" href={details.official_portal_url} target="_blank" rel="noopener noreferrer">
                  <ExternalLink size={14} aria-hidden="true" /> {t('schemeDetails.openOfficialPortal')} <ArrowUpRight size={14} aria-hidden="true" />
                </a>
              ) : (
                <p className="detail-empty">{t('schemeDetails.notEstablished')}</p>
              )}
            </DetailSection>

            {/* 9. Official source references */}
            <DetailSection sectionId="official-sources" title={t('schemeDetails.officialSources')}>
              {details.sources.length === 0 ? <p className="detail-empty">{t('schemeDetails.noSources')}</p> : (
                <ul className="detail-list source-list">
                  {details.sources.map((source) => {
                    const isPrimary = PRIMARY_SOURCE_TYPES.has(source.source_type)
                    return (
                      <li key={source.source_id}>
                        <strong>{source.title}</strong>
                        <p>{source.publisher} · {source.source_type.replaceAll('_', ' ')}</p>
                        <p className="detail-meta">
                          <span className={`source-kind-badge ${isPrimary ? 'source-kind-badge--primary' : 'source-kind-badge--summary'}`}>
                            {isPrimary ? t('schemeDetails.sourcePrimaryLabel') : t('schemeDetails.sourceSummaryLabel')}
                          </span>
                        </p>
                        <p className="detail-meta">{source.verification_status.replaceAll('_', ' ')}{source.published_at ? ` · ${t('schemeDetails.published')} ${showDate(source.published_at)}` : ''}{source.effective_from || source.effective_until ? ` · ${t('schemeDetails.effective')} ${showDate(source.effective_from) ?? '—'} ${t('schemeDetails.to')} ${showDate(source.effective_until) ?? '—'}` : ''}</p>
                        <p className="detail-meta">{t('schemeDetails.lastChecked')} {showDate(source.last_checked_at) ?? t('schemeDetails.notRecorded')}{source.evidence_location ? ` · ${source.evidence_location}` : ''}</p>
                        <a className="official-link" href={source.url} target="_blank" rel="noopener noreferrer">{t('schemeDetails.openSource')} <ArrowUpRight size={14} aria-hidden="true" /></a>
                      </li>
                    )
                  })}
                </ul>
              )}
            </DetailSection>

            {/* 10. Last checked date & validity */}
            <DetailSection sectionId="validity" title={t('schemeDetails.validity')}>
              <dl className="detail-fields">
                <div>
                  <dt>{t('schemeDetails.lastChecked')}</dt>
                  <dd>{showDate(latestChecked) ?? t('schemeDetails.notRecorded')}</dd>
                </div>
                {hasValidityDates && (effectiveFrom || effectiveUntil) && (
                  <div><dt>{t('schemeDetails.effectivePeriod')}</dt><dd>{effectiveFrom ?? t('schemeDetails.notSpecified')} {t('schemeDetails.to')} {effectiveUntil ?? t('schemeDetails.notSpecified')}</dd></div>
                )}
                {lastApplicationDate && <div><dt>{t('schemeDetails.lastApplicationDate')}</dt><dd>{lastApplicationDate}</dd></div>}
              </dl>
              {!hasValidityDates && <p className="detail-empty">{t('schemeDetails.noValidity')}</p>}
            </DetailSection>

            {/* 11. Research and review status */}
            <DetailSection sectionId="review-status" title={t('schemeDetails.reviewStatusHeading')}>
              <p>
                <span className={`status-badge status-badge--${details.verification_status}`}>
                  {t(schemeStatusKeys[details.verification_status])}
                </span>
              </p>
              {details.last_verified_at && (
                <p className="detail-meta">{t('schemeDetails.lastVerified')} {showDate(details.last_verified_at)}</p>
              )}
              <p className="detail-caveat">{t('schemeDetails.reviewStatusNote')}</p>
            </DetailSection>

            {/* 12. Unresolved information and policy questions */}
            <DetailSection sectionId="unresolved-questions" title={t('schemeDetails.unresolvedHeading')}>
              {(details.missing_rule_ids.length > 0 || details.missing_source_ids.length > 0 || details.eligibility_criteria.length === 0 || hasSummaryOnlySources) ? (
                <ul className="detail-list">
                  {details.missing_rule_ids.length > 0 && (
                    <li className="missing-reference" role="status">
                      <Info size={14} aria-hidden="true" /> <strong>{t('schemeDetails.missingRulesStrong')}</strong> {t('schemeDetails.missingRulesRefs')} {details.missing_rule_ids.join(', ')}.
                    </li>
                  )}
                  {details.missing_source_ids.length > 0 && (
                    <li className="missing-reference" role="status">
                      <Info size={14} aria-hidden="true" /> <strong>{t('schemeDetails.missingSourcesStrong')}</strong> {t('schemeDetails.missingSourcesRefs')} {details.missing_source_ids.join(', ')}.
                    </li>
                  )}
                  {details.eligibility_criteria.length === 0 && (
                    <li>{t('schemeDetails.unresolvedEligibilityGap')}</li>
                  )}
                  {hasSummaryOnlySources && (
                    <li>{t('schemeDetails.unresolvedPrimaryDocGap')}</li>
                  )}
                </ul>
              ) : (
                <p className="detail-empty">{t('schemeDetails.noUnresolvedQuestions')}</p>
              )}
            </DetailSection>
          </div>
        </div>
      )}
    </section>
  )
}

function DetailSection({ sectionId, title, children }: { sectionId: string; title: string; children: ReactNode }) {
  const [open, setOpen] = useState(true)
  return (
    <section className="detail-section detail-card" aria-labelledby={`detail-${sectionId}`}>
      <button
        type="button"
        className="detail-section-toggle"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
      >
        <h3 id={`detail-${sectionId}`}>{title}</h3>
        <ChevronDown size={16} className={`detail-chevron${open ? ' detail-chevron--open' : ''}`} aria-hidden="true" />
      </button>
      {open && <div className="detail-section-body">{children}</div>}
    </section>
  )
}
