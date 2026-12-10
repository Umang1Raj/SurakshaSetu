import { ArrowLeft, ArrowUpRight } from 'lucide-react'
import type { ReactNode } from 'react'
import type { SchemeDetails as SchemeDetailsData } from '../../types/schemes'

interface SchemeDetailsProps {
  details: SchemeDetailsData | null
  loading: boolean
  error: string | null
  onBack: () => void
}

const schemeStatusLabels: Record<SchemeDetailsData['verification_status'], string> = {
  reviewed: 'Reviewed',
  unverified: 'Unverified',
  in_review: 'In review',
  needs_update: 'Needs update',
  conflicting: 'Conflicting',
}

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

function showValue(value: unknown): string {
  if (typeof value === 'string') return value
  if (value === null) return 'Not specified'
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value)
}

export function SchemeDetails({ details, loading, error, onBack }: SchemeDetailsProps) {
  const effectiveFrom = showValidityDate(details?.validity.effective_from)
  const effectiveUntil = showValidityDate(details?.validity.effective_until)
  const lastApplicationDate = showValidityDate(details?.validity.last_application_date)
  const hasValidityDates = Boolean(effectiveFrom || effectiveUntil || lastApplicationDate)

  return (
    <section className="scheme-details" aria-labelledby="scheme-details-title" aria-live="polite">
      <button className="back-to-results" type="button" onClick={onBack}>
        <ArrowLeft size={16} aria-hidden="true" /> Back to search results
      </button>
      {!details && <h2 className="sr-only" id="scheme-details-title">Scheme details</h2>}
      {loading && <p className="form-message" role="status">Loading scheme details…</p>}
      {error && <p className="discovery-error" role="alert">{error}</p>}
      {details && !loading && (
        <>
          <header className="details-header">
            <span className="eyebrow">SCHEME DETAILS</span>
            <h2 id="scheme-details-title">{details.name}</h2>
            {details.official_name && <p className="details-official-name">{details.official_name}</p>}
            <p className="scheme-card-jurisdiction">{details.jurisdiction.name} · {details.jurisdiction.level.replace('_', ' ')}</p>
            <span className={`status-badge status-badge--${details.verification_status}`}>
              {schemeStatusLabels[details.verification_status]}
            </span>
            {details.last_verified_at && <p className="detail-meta">Last verified {showDate(details.last_verified_at)}</p>}
            <p className="details-summary">{details.summary}</p>
            <div className="scheme-card-tags">
              {details.categories.map((category) => <span className="scheme-tag" key={category}>{category.replaceAll('_', ' ')}</span>)}
            </div>
          </header>

          <DetailSection title="Validity">
            {!hasValidityDates
              ? <p className="detail-empty">No validity dates are listed.</p>
              : (
                <dl className="detail-fields">
                  {(effectiveFrom || effectiveUntil) && (
                    <div><dt>Effective period</dt><dd>{effectiveFrom ?? 'Not specified'} to {effectiveUntil ?? 'Not specified'}</dd></div>
                  )}
                  {lastApplicationDate && <div><dt>Last application date</dt><dd>{lastApplicationDate}</dd></div>}
                </dl>
              )}
          </DetailSection>

          {details.missing_rule_ids.length > 0 && (
            <div className="missing-reference" role="status">
              <strong>Some eligibility rules are unavailable.</strong> Missing rule references: {details.missing_rule_ids.join(', ')}.
            </div>
          )}
          {details.missing_source_ids.length > 0 && (
            <div className="missing-reference" role="status">
              <strong>Some source records are unavailable.</strong> Missing source references: {details.missing_source_ids.join(', ')}.
            </div>
          )}

          <DetailSection title="Benefits">
            {details.benefits.length === 0 ? <p className="detail-empty">No benefit details are listed.</p> : (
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

          <DetailSection title="Eligibility criteria">
            <p className="detail-caveat">These are scheme criteria only. Viewing them does not check an individual’s eligibility.</p>
            {details.eligibility_criteria.length === 0 ? <p className="detail-empty">No eligibility criteria are available.</p> : (
              <ul className="detail-list">
                {details.eligibility_criteria.map((criterion) => (
                  <li key={criterion.rule_id}>
                    <strong>{criterion.description}</strong>
                    <dl className="detail-fields">
                      <div><dt>Field</dt><dd>{criterion.field} ({criterion.field_type})</dd></div>
                      <div><dt>Rule</dt><dd>{criterion.operator}: {showValue(criterion.expected_value)}</dd></div>
                      <div><dt>Evaluation support</dt><dd>{criterion.evaluation_support.replaceAll('_', ' ')}</dd></div>
                      <div><dt>Verification</dt><dd>{criterion.verification_status.replaceAll('_', ' ')}</dd></div>
                      {(criterion.effective_from || criterion.effective_until) && (
                        <div><dt>Effective dates</dt><dd>{showDate(criterion.effective_from) ?? '—'} to {showDate(criterion.effective_until) ?? '—'}</dd></div>
                      )}
                    </dl>
                  </li>
                ))}
              </ul>
            )}
          </DetailSection>

          <DetailSection title="Required documents">
            {details.required_documents.length === 0 ? <p className="detail-empty">No document details are listed.</p> : (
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

          <DetailSection title="Application process">
            {details.application_steps.length === 0 ? <p className="detail-empty">No application steps are listed.</p> : (
              <ol className="detail-list application-steps">
                {[...details.application_steps].sort((a, b) => a.step_number - b.step_number).map((step) => (
                  <li key={step.step_number}>
                    <strong>Step {step.step_number}</strong><p>{step.instruction}</p>
                    {step.url && <a className="official-link" href={step.url} target="_blank" rel="noopener noreferrer">Open application link <ArrowUpRight size={14} aria-hidden="true" /></a>}
                  </li>
                ))}
              </ol>
            )}
            {details.official_portal_url && <a className="official-link" href={details.official_portal_url} target="_blank" rel="noopener noreferrer">Open official portal <ArrowUpRight size={14} aria-hidden="true" /></a>}
          </DetailSection>

          <DetailSection title="Official sources">
            {details.sources.length === 0 ? <p className="detail-empty">No source records are available.</p> : (
              <ul className="detail-list source-list">
                {details.sources.map((source) => (
                  <li key={source.source_id}>
                    <strong>{source.title}</strong><p>{source.publisher} · {source.source_type.replaceAll('_', ' ')}</p>
                    <p className="detail-meta">{source.verification_status.replaceAll('_', ' ')}{source.published_at ? ` · Published ${showDate(source.published_at)}` : ''}{source.effective_from || source.effective_until ? ` · Effective ${showDate(source.effective_from) ?? '—'} to ${showDate(source.effective_until) ?? '—'}` : ''}</p>
                    <p className="detail-meta">Last checked {showDate(source.last_checked_at) ?? 'Not recorded'}{source.evidence_location ? ` · ${source.evidence_location}` : ''}</p>
                    <a className="official-link" href={source.url} target="_blank" rel="noopener noreferrer">Open source <ArrowUpRight size={14} aria-hidden="true" /></a>
                  </li>
                ))}
              </ul>
            )}
          </DetailSection>
        </>
      )}
    </section>
  )
}

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="detail-section" aria-labelledby={`detail-${title.toLowerCase().replaceAll(' ', '-')}`}>
      <h3 id={`detail-${title.toLowerCase().replaceAll(' ', '-')}`}>{title}</h3>
      {children}
    </section>
  )
}
