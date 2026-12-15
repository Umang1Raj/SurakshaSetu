import type { HealthResponse } from '../types/health'
import type {
  ApplicationStep,
  Benefit,
  EligibilityFieldType,
  EligibilityRuleOperator,
  EvaluationSupport,
  EligibilityCriterion,
  Jurisdiction,
  RequiredDocument,
  RuleVerificationStatus,
  SchemeCategory,
  SchemeDetails,
  SchemeSearchItem,
  SchemeSearchRequest,
  SchemeSearchResponse,
  SchemeSourceDetails,
  SchemeSourceReference,
  SourceType,
} from '../types/schemes'

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(readonly status: number, readonly kind: 'http' | 'network' | 'contract' = 'http') {
    super(apiErrorMessage(status, kind))
    this.name = 'ApiError'
  }
}

function apiErrorMessage(status: number, kind: ApiError['kind']): string {
  if (kind === 'network') return 'We could not connect to scheme services. Check your connection and try again.'
  if (kind === 'contract') return 'Scheme information could not be read right now. Please try again later.'
  if (status === 400) return 'That search could not be completed. Review your search and try again.'
  if (status === 404) return 'This scheme is no longer available. Return to the results and choose another scheme.'
  if (status === 503) return 'Scheme discovery is temporarily unavailable. Please try again later.'
  return 'We could not load scheme information right now. Please try again later.'
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isString(value: unknown): value is string {
  return typeof value === 'string'
}

function isNullableString(value: unknown): value is string | null {
  return value === null || isString(value)
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(isString)
}

function isOneOf<const Values extends readonly string[]>(value: unknown, values: Values): value is Values[number] {
  return typeof value === 'string' && values.includes(value)
}

const categories = [
  'agriculture', 'education', 'employment', 'health', 'housing', 'social_security',
  'food_security', 'pension', 'women_and_child', 'financial_inclusion', 'entrepreneurship',
  'skill_development', 'disability', 'rural_development', 'other',
] as const satisfies readonly SchemeCategory[]
const schemeStatuses = ['unverified', 'in_review', 'reviewed', 'needs_update', 'conflicting'] as const
const sourceStatuses = ['unverified', 'verified', 'unavailable', 'superseded', 'conflicting'] as const
const eligibilityFieldTypes = ['string', 'number', 'integer', 'boolean', 'string_array', 'number_array', 'integer_array'] as const satisfies readonly EligibilityFieldType[]
const eligibilityOperators = [
  'equals', 'not_equals', 'greater_than', 'greater_than_or_equal', 'less_than', 'less_than_or_equal',
  'in', 'not_in', 'contains', 'is_true', 'is_false',
] as const satisfies readonly EligibilityRuleOperator[]
const evaluationSupports = ['supported', 'unsupported'] as const satisfies readonly EvaluationSupport[]
const ruleStatuses = ['unverified', 'in_review', 'reviewed', 'needs_update', 'conflicting'] as const satisfies readonly RuleVerificationStatus[]
const sourceTypes = [
  'scheme_guideline', 'government_order', 'official_notification', 'official_scheme_portal',
  'department_page', 'application_portal', 'official_faq', 'other_official',
] as const satisfies readonly SourceType[]

function isJurisdiction(value: unknown): value is Jurisdiction {
  return isRecord(value)
    && isOneOf(value.level, ['central', 'state', 'union_territory'])
    && isString(value.name)
    && isNullableString(value.state_or_ut_code)
}

function isSourceReference(value: unknown): value is SchemeSourceReference {
  return isRecord(value)
    && isString(value.source_id)
    && isString(value.title)
    && isString(value.url)
    && isOneOf(value.verification_status, sourceStatuses)
}

function isSearchItem(value: unknown): value is SchemeSearchItem {
  return isRecord(value)
    && isString(value.scheme_id)
    && isString(value.name)
    && isNullableString(value.official_name)
    && isJurisdiction(value.jurisdiction)
    && Array.isArray(value.categories) && value.categories.every((category) => isOneOf(category, categories))
    && isString(value.summary)
    && isOneOf(value.verification_status, schemeStatuses)
    && Array.isArray(value.sources) && value.sources.every(isSourceReference)
    && isStringArray(value.missing_source_ids)
}

function isSearchResponse(value: unknown): value is SchemeSearchResponse {
  return isRecord(value)
    && Array.isArray(value.items) && value.items.every(isSearchItem)
    && isNullableString(value.next_cursor)
}

function isBenefit(value: unknown): value is Benefit {
  return isRecord(value)
    && isString(value.description)
    && (value.amount === null || typeof value.amount === 'number')
    && isNullableString(value.currency)
    && isNullableString(value.frequency)
    && isStringArray(value.source_ids)
}

function isCriterion(value: unknown): value is EligibilityCriterion {
  return isRecord(value)
    && isString(value.rule_id) && isString(value.criterion_id) && isString(value.description)
    && isString(value.field)
    && isOneOf(value.field_type, eligibilityFieldTypes)
    && isOneOf(value.operator, eligibilityOperators)
    && 'expected_value' in value && isNullableString(value.unit)
    && isOneOf(value.evaluation_support, evaluationSupports)
    && isOneOf(value.verification_status, ruleStatuses)
    && isNullableString(value.effective_from) && isNullableString(value.effective_until)
    && isStringArray(value.source_ids)
}

function isRequiredDocument(value: unknown): value is RequiredDocument {
  return isRecord(value) && isString(value.name)
    && isOneOf(value.requirement_type, ['required', 'conditional', 'optional'])
    && isNullableString(value.notes) && isStringArray(value.source_ids)
}

function isApplicationStep(value: unknown): value is ApplicationStep {
  return isRecord(value) && Number.isInteger(value.step_number) && isString(value.instruction)
    && isNullableString(value.url) && isStringArray(value.source_ids)
}

function isSourceDetails(value: unknown): value is SchemeSourceDetails {
  return isSourceReference(value)
    && isRecord(value)
    && isString(value.publisher) && isOneOf(value.source_type, sourceTypes) && isJurisdiction(value.jurisdiction)
    && isNullableString(value.published_at) && isNullableString(value.effective_from)
    && isNullableString(value.effective_until) && isString(value.retrieved_at)
    && isNullableString(value.last_checked_at) && isNullableString(value.language)
    && isNullableString(value.evidence_location)
}

function isDetails(value: unknown): value is SchemeDetails {
  return isRecord(value)
    && isString(value.scheme_id) && isString(value.name) && isNullableString(value.official_name)
    && isJurisdiction(value.jurisdiction)
    && Array.isArray(value.categories) && value.categories.every((category) => isOneOf(category, categories))
    && isString(value.summary)
    && Array.isArray(value.benefits) && value.benefits.every(isBenefit)
    && Array.isArray(value.eligibility_criteria) && value.eligibility_criteria.every(isCriterion)
    && isStringArray(value.missing_rule_ids)
    && Array.isArray(value.required_documents) && value.required_documents.every(isRequiredDocument)
    && Array.isArray(value.application_steps) && value.application_steps.every(isApplicationStep)
    && isNullableString(value.official_portal_url)
    && isRecord(value.validity)
    && isNullableString(value.validity.effective_from)
    && isNullableString(value.validity.effective_until)
    && isNullableString(value.validity.last_application_date)
    && isOneOf(value.verification_status, schemeStatuses)
    && isNullableString(value.last_verified_at)
    && Array.isArray(value.sources) && value.sources.every(isSourceDetails)
    && isStringArray(value.missing_source_ids)
}

async function requestJson<T>(
  url: string,
  init: RequestInit,
  validate: (payload: unknown) => payload is T,
): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, init)
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError(0, 'network')
  }
  if (!response.ok) throw new ApiError(response.status)

  let payload: unknown
  try {
    payload = await response.json()
  } catch {
    throw new ApiError(response.status, 'contract')
  }
  if (!validate(payload)) throw new ApiError(response.status, 'contract')
  return payload
}

export function searchSchemes(request: SchemeSearchRequest, signal?: AbortSignal): Promise<SchemeSearchResponse> {
  return requestJson(
    `${apiBaseUrl}/api/v1/schemes/search`,
    {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
      signal,
    },
    isSearchResponse,
  )
}

export function fetchSchemeDetails(schemeId: string, signal?: AbortSignal): Promise<SchemeDetails> {
  return requestJson(
    `${apiBaseUrl}/api/v1/schemes/${encodeURIComponent(schemeId)}`,
    { headers: { Accept: 'application/json' }, signal },
    isDetails,
  )
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/health`, {
    headers: { Accept: 'application/json' },
    signal,
  })

  if (!response.ok) {
    throw new Error(`Health request failed with status ${response.status}`)
  }

  const payload: unknown = await response.json()
  if (
    typeof payload !== 'object' ||
    payload === null ||
    !('status' in payload) || payload.status !== 'healthy' ||
    !('service' in payload) || typeof payload.service !== 'string' ||
    !('version' in payload) || typeof payload.version !== 'string'
  ) {
    throw new Error('Health response did not match the expected contract')
  }

  return payload as HealthResponse
}

export async function evaluateSchemeEligibility(
  schemeId: string,
  payload: import('../types/eligibility').EligibilityEvaluationRequest,
  signal?: AbortSignal,
): Promise<import('../types/eligibility').EligibilityEvaluationResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/schemes/${encodeURIComponent(schemeId)}/eligibility/evaluate`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new Error(`Eligibility evaluation failed with status ${response.status}`)
  }
  return (await response.json()) as import('../types/eligibility').EligibilityEvaluationResponse
}

export async function fetchAdminGovernanceSnapshot(
  bearerToken?: string,
  signal?: AbortSignal,
): Promise<{
  sources: Array<Record<string, unknown>>
  geographyVersions: Array<Record<string, unknown>>
  auditEvents: Array<Record<string, unknown>>
}> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (bearerToken) {
    headers.Authorization = `Bearer ${bearerToken}`
  }
  const [srcResp, geoResp, audResp] = await Promise.all([
    fetch(`${apiBaseUrl}/api/v1/admin/policy-review/sources`, { headers, signal }),
    fetch(`${apiBaseUrl}/api/v1/admin/policy-review/geography-versions`, { headers, signal }),
    fetch(`${apiBaseUrl}/api/v1/admin/policy-review/audit-events`, { headers, signal }),
  ])
  for (const r of [srcResp, geoResp, audResp]) {
    if (!r.ok) {
      throw new Error(`Governance endpoint returned HTTP ${r.status}`)
    }
  }
  return {
    sources: (await srcResp.json()) as Array<Record<string, unknown>>,
    geographyVersions: (await geoResp.json()) as Array<Record<string, unknown>>,
    auditEvents: (await audResp.json()) as Array<Record<string, unknown>>,
  }
}

export async function approveGeographicCoverage(
  datasetVersionId: string,
  payload: {
    coverage_complete: boolean
    includes_subsequent_notifications: boolean
    rationale: string
  },
  bearerToken?: string,
  signal?: AbortSignal,
): Promise<Record<string, unknown>> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  }
  if (bearerToken) {
    headers.Authorization = `Bearer ${bearerToken}`
  }
  const response = await fetch(
    `${apiBaseUrl}/api/v1/policy-review/geography-versions/${encodeURIComponent(datasetVersionId)}/coverage-approval`,
    {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      signal,
    },
  )
  if (!response.ok) {
    throw new Error(`Coverage approval failed with HTTP ${response.status}`)
  }
  return (await response.json()) as Record<string, unknown>
}

export async function fetchIntegrationStatus(
  signal?: AbortSignal,
): Promise<import('../types/integrations').IntegrationStatusResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/integrations/status`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw new Error(`Integration status failed with HTTP ${response.status}`)
  }
  return (await response.json()) as import('../types/integrations').IntegrationStatusResponse
}

export async function queryAssistant(
  payload: import('../types/integrations').AssistantQueryRequest,
  signal?: AbortSignal,
): Promise<import('../types/integrations').AssistantQueryResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/assistant/query`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new Error(`Assistant query failed with HTTP ${response.status}`)
  }
  return (await response.json()) as import('../types/integrations').AssistantQueryResponse
}

export async function fetchLanguageCapabilities(
  signal?: AbortSignal,
): Promise<import('../types/integrations').LanguageCapabilitiesResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/languages/capabilities`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) {
    throw new Error(`Language capabilities failed with HTTP ${response.status}`)
  }
  return (await response.json()) as import('../types/integrations').LanguageCapabilitiesResponse
}

export async function transcribeSpeech(
  payload: import('../types/integrations').SttTranscribeRequest,
  signal?: AbortSignal,
): Promise<import('../types/integrations').SttTranscribeResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/languages/stt/transcribe`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new Error(`Speech transcription failed with HTTP ${response.status}`)
  }
  return (await response.json()) as import('../types/integrations').SttTranscribeResponse
}

export async function translateText(
  payload: import('../types/integrations').TranslateRequest,
  signal?: AbortSignal,
): Promise<import('../types/integrations').TranslateResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/languages/translate`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new Error(`Translation failed with HTTP ${response.status}`)
  }
  return (await response.json()) as import('../types/integrations').TranslateResponse
}

export async function synthesizeSpeech(
  payload: import('../types/integrations').TtsSynthesizeRequest,
  signal?: AbortSignal,
): Promise<import('../types/integrations').TtsSynthesizeResponse> {
  const response = await fetch(`${apiBaseUrl}/api/v1/languages/tts/synthesize`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new Error(`Speech synthesis failed with HTTP ${response.status}`)
  }
  return (await response.json()) as import('../types/integrations').TtsSynthesizeResponse
}

export async function submitTownNotification(
  payload: {
    notification_number: string
    issuing_authority: string
    state_or_ut: string
    publication_date: string
    effective_date: string
    town_name: string
    census_code?: string | null
    ulb_code?: string | null
    source_url: string
    document_digest?: string | null
  },
  bearerToken?: string,
  signal?: AbortSignal,
): Promise<Record<string, unknown>> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  }
  if (bearerToken) {
    headers.Authorization = `Bearer ${bearerToken}`
  }
  const response = await fetch(`${apiBaseUrl}/api/v1/policy-review/town-notifications`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    throw new Error(`Town notification submission failed with HTTP ${response.status}`)
  }
  return (await response.json()) as Record<string, unknown>
}

export async function fetchRuntimeMode(
  signal?: AbortSignal,
): Promise<{ research_mode: boolean; eligibility_enabled: boolean }> {
  const response = await fetch(`${apiBaseUrl}/api/v1/health/mode`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) return { research_mode: false, eligibility_enabled: false }
  const data = (await response.json()) as Partial<{ research_mode: boolean; eligibility_enabled: boolean }>
  return {
    research_mode: Boolean(data.research_mode),
    eligibility_enabled: Boolean(data.eligibility_enabled),
  }
}
