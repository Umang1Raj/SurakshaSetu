"""Strict Pydantic representations of the canonical knowledge-base records."""

from .eligibility_rule import (
    EligibilityRuleRecord,
    EvaluationSupport,
    FieldType,
    GroupOperator,
    RuleOperator,
    VerificationStatus as RuleVerificationStatus,
)
from .scheme import (
    ApplicationStep,
    Benefit,
    Category,
    DocumentRequirement,
    Jurisdiction,
    JurisdictionLevel,
    SchemeRecord,
    SchemeValidity,
    VerificationStatus as SchemeVerificationStatus,
)
from .source import (
    SourceRecord,
    SourceType,
    VerificationStatus as SourceVerificationStatus,
)

__all__ = [
    "ApplicationStep",
    "Benefit",
    "Category",
    "DocumentRequirement",
    "EligibilityRuleRecord",
    "EvaluationSupport",
    "FieldType",
    "GroupOperator",
    "Jurisdiction",
    "JurisdictionLevel",
    "RuleOperator",
    "RuleVerificationStatus",
    "SchemeRecord",
    "SchemeValidity",
    "SchemeVerificationStatus",
    "SourceRecord",
    "SourceType",
    "SourceVerificationStatus",
]
