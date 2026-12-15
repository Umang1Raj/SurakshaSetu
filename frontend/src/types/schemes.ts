export type SchemeCategory =
  | 'agriculture'
  | 'education'
  | 'employment'
  | 'health'
  | 'housing'
  | 'social_security'
  | 'food_security'
  | 'pension'
  | 'women_and_child'
  | 'financial_inclusion'
  | 'entrepreneurship'
  | 'skill_development'
  | 'disability'
  | 'rural_development'
  | 'other'

export type SchemeVerificationStatus =
  | 'unverified'
  | 'in_review'
  | 'reviewed'
  | 'needs_update'
  | 'conflicting'

export type SourceVerificationStatus =
  | 'unverified'
  | 'verified'
  | 'unavailable'
  | 'superseded'
  | 'conflicting'

export type EligibilityFieldType =
  | 'string'
  | 'number'
  | 'integer'
  | 'boolean'
  | 'string_array'
  | 'number_array'
  | 'integer_array'

export type EligibilityRuleOperator =
  | 'equals'
  | 'not_equals'
  | 'greater_than'
  | 'greater_than_or_equal'
  | 'less_than'
  | 'less_than_or_equal'
  | 'in'
  | 'not_in'
  | 'contains'
  | 'is_true'
  | 'is_false'

export type EvaluationSupport = 'supported' | 'unsupported'
export type RuleVerificationStatus = 'unverified' | 'in_review' | 'reviewed' | 'needs_update' | 'conflicting'
export type SourceType =
  | 'scheme_guideline'
  | 'government_order'
  | 'official_notification'
  | 'official_scheme_portal'
  | 'department_page'
  | 'application_portal'
  | 'official_faq'
  | 'other_official'

export interface Jurisdiction {
  level: 'central' | 'state' | 'union_territory'
  name: string
  state_or_ut_code: string | null
}

export interface SchemeSearchRequest {
  query?: string
  jurisdiction?: {
    level?: Jurisdiction['level']
    name?: string
    state_or_ut_code?: string
  }
  categories?: SchemeCategory[]
  language: 'en'
  limit: number
  cursor?: string | null
}

export interface SchemeSourceReference {
  source_id: string
  title: string
  url: string
  verification_status: SourceVerificationStatus
}

export interface SchemeSearchItem {
  scheme_id: string
  name: string
  official_name: string | null
  jurisdiction: Jurisdiction
  categories: SchemeCategory[]
  summary: string
  verification_status: SchemeVerificationStatus
  sources: SchemeSourceReference[]
  missing_source_ids: string[]
}

export interface SchemeSearchResponse {
  items: SchemeSearchItem[]
  next_cursor: string | null
}

export interface Benefit {
  description: string
  amount: number | null
  currency: string | null
  frequency: string | null
  source_ids: string[]
}

export interface EligibilityCriterion {
  rule_id: string
  criterion_id: string
  description: string
  field: string
  field_type: EligibilityFieldType
  operator: EligibilityRuleOperator
  expected_value: unknown
  unit: string | null
  evaluation_support: EvaluationSupport
  verification_status: RuleVerificationStatus
  effective_from: string | null
  effective_until: string | null
  source_ids: string[]
}

export interface RequiredDocument {
  name: string
  requirement_type: 'required' | 'conditional' | 'optional'
  notes: string | null
  source_ids: string[]
}

export interface ApplicationStep {
  step_number: number
  instruction: string
  url: string | null
  source_ids: string[]
}

export interface SchemeSourceDetails extends SchemeSourceReference {
  publisher: string
  source_type: SourceType
  jurisdiction: Jurisdiction
  published_at: string | null
  effective_from: string | null
  effective_until: string | null
  retrieved_at: string
  last_checked_at: string | null
  language: string | null
  evidence_location: string | null
}

export interface SchemeDetails {
  scheme_id: string
  name: string
  official_name: string | null
  jurisdiction: Jurisdiction
  categories: SchemeCategory[]
  summary: string
  benefits: Benefit[]
  eligibility_criteria: EligibilityCriterion[]
  missing_rule_ids: string[]
  required_documents: RequiredDocument[]
  application_steps: ApplicationStep[]
  official_portal_url: string | null
  validity: {
    effective_from: string | null
    effective_until: string | null
    last_application_date: string | null
  }
  verification_status: SchemeVerificationStatus
  last_verified_at: string | null
  sources: SchemeSourceDetails[]
  missing_source_ids: string[]
}
