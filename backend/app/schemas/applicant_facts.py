"""Applicant fact inputs and trusted, server-enriched fact envelopes."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any

from pydantic import Field, StrictStr, model_validator
from pydantic_core import PydanticCustomError

from app.schemas.knowledge_base.common import AwareDateTime, StrictModel
from app.schemas.knowledge_base.policy_inventory import PolicyVertical


class FactProvenance(StrEnum):
    SELF_DECLARED = "self_declared"
    DOCUMENT_SUPPORTED = "document_supported"
    OFFICIALLY_VERIFIED = "officially_verified"


class FactVerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"


class ClientFactInput(StrictModel):
    """Untrusted API input. Extra provenance keys are forbidden."""

    fact_id: StrictStr = Field(min_length=1, max_length=128)
    value: Any


class EligibilityEvaluationRequest(StrictModel):
    vertical: PolicyVertical
    facts: dict[str, ClientFactInput] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def reject_legacy_body(cls, value: Any) -> Any:
        if isinstance(value, dict) and ("vertical" not in value or "facts" not in value):
            raise PydanticCustomError("unsupported_legacy_input", "legacy applicant dictionaries are unsupported")
        return value

    @model_validator(mode="after")
    def validate_fact_keys(self) -> "EligibilityEvaluationRequest":
        if any(key != fact.fact_id for key, fact in self.facts.items()):
            raise ValueError("fact map keys must match fact_id")
        return self


class ApplicantFact(StrictModel):
    """Trusted internal envelope; only trusted server code should construct it."""

    fact_id: StrictStr = Field(min_length=1, max_length=128)
    value: Any
    provenance: FactProvenance
    verification_status: FactVerificationStatus
    evidence_reference: Annotated[StrictStr, Field(pattern=r"^evidence:[A-Za-z0-9._:-]+$")] | None = None
    verified_at: AwareDateTime | None = None
    verified_by: StrictStr | None = None

    @model_validator(mode="after")
    def validate_evidence_provenance(self) -> "ApplicantFact":
        if self.provenance is FactProvenance.SELF_DECLARED:
            if self.verification_status is not FactVerificationStatus.UNVERIFIED:
                raise ValueError("self-declared facts must be unverified")
            if any((self.evidence_reference, self.verified_at, self.verified_by)):
                raise ValueError("self-declared facts cannot include verification metadata")
        else:
            if self.verification_status is not FactVerificationStatus.VERIFIED:
                raise ValueError("supported facts require verified status")
            if not self.evidence_reference or not self.evidence_reference.strip():
                raise ValueError("supported facts require an evidence reference")
            if self.verified_at is None or not self.verified_by or not self.verified_by.strip():
                raise ValueError("supported facts require verifier metadata")
        return self


class ApplicantFacts(StrictModel):
    facts: dict[str, ApplicantFact] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_fact_ids(self) -> "ApplicantFacts":
        if any(key != fact.fact_id for key, fact in self.facts.items()):
            raise ValueError("fact map keys must match fact_id")
        return self


def from_client_request(request: EligibilityEvaluationRequest) -> ApplicantFacts:
    """Mark every caller-provided value self-declared; client trust claims cannot enter."""
    return ApplicantFacts(
        facts={
            key: ApplicantFact(
                fact_id=value.fact_id,
                value=value.value,
                provenance=FactProvenance.SELF_DECLARED,
                verification_status=FactVerificationStatus.UNVERIFIED,
            )
            for key, value in request.facts.items()
        }
    )
