export type EvaluationOutcome = "pass" | "fail" | "unknown";

export interface ApplicantFactInput {
  fact_id: string;
  value: boolean | number | string | string[];
}

export interface EligibilityEvaluationRequest {
  vertical: "blc" | "ahp" | "arh" | "iss";
  facts: Record<string, ApplicantFactInput>;
}

export interface EligibilityGateIssue {
  record_type: string;
  record_id: string;
  reason_code: string;
}

export interface RuleEvaluationResult {
  rule_id: string;
  criterion_id: string;
  outcome: EvaluationOutcome;
  reason_code: string;
  authoritative: boolean;
}

export interface GroupEvaluationResult {
  scheme_id: string;
  group_id: string;
  group_operator: string;
  outcome: EvaluationOutcome;
  reason_code: string;
  condition_results: RuleEvaluationResult[];
  authoritative: boolean;
}

export interface SchemeEvaluationResult {
  scheme_id: string;
  outcome: EvaluationOutcome;
  reason_code: string;
  group_results: GroupEvaluationResult[];
  authoritative: boolean;
}

export interface EligibilityEvaluationResponse {
  scheme_id: string;
  outcome: EvaluationOutcome;
  gates_passed: boolean;
  issues: EligibilityGateIssue[];
  rule_ids: string[];
  source_ids: string[];
  evaluation_date: string;
  evaluated_at: string;
  scheme_result: SchemeEvaluationResult | null;
  vertical: string | null;
  authoritative: boolean;
}
