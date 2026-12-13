"""Typed public response models for eligibility evaluation."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.services.eligibility_aggregator import (
    GroupEvaluationReason,
    SchemeEvaluationReason,
)
from app.services.eligibility_evaluator import EvaluationOutcome, EvaluationReason
from app.services.eligibility_gate import (
    EligibilityGateIssueCode,
    GateRecordType,
)
from app.schemas.knowledge_base import GroupOperator
from app.schemas.knowledge_base import PolicyVertical


class _ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", frozen=True)


class EligibilityGateIssueResponse(_ResponseModel):
    record_type: GateRecordType
    record_id: str
    reason_code: EligibilityGateIssueCode


class EligibilityConditionResultResponse(_ResponseModel):
    rule_id: str
    scheme_id: str
    criterion_id: str
    outcome: EvaluationOutcome
    reason_code: EvaluationReason
    source_ids: tuple[str, ...]
    rule_version: int
    authoritative: bool = False


class EligibilityGroupResultResponse(_ResponseModel):
    scheme_id: str
    group_id: str
    group_operator: GroupOperator
    outcome: EvaluationOutcome
    reason_code: GroupEvaluationReason
    condition_results: tuple[EligibilityConditionResultResponse, ...]
    authoritative: bool = False


class EligibilitySchemeResultResponse(_ResponseModel):
    scheme_id: str
    outcome: EvaluationOutcome
    reason_code: SchemeEvaluationReason
    group_results: tuple[EligibilityGroupResultResponse, ...]
    authoritative: bool = False


class EligibilityEvaluationResponse(_ResponseModel):
    scheme_id: str
    outcome: EvaluationOutcome
    gates_passed: bool
    issues: tuple[EligibilityGateIssueResponse, ...]
    rule_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    evaluation_date: date
    evaluated_at: datetime
    scheme_result: EligibilitySchemeResultResponse | None
    vertical: PolicyVertical
    authoritative: bool
