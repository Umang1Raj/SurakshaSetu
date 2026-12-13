"""Human-reviewed completeness inventory for eligibility policy."""

from __future__ import annotations

from enum import StrEnum
from hashlib import sha256
import json
from typing import Annotated

from pydantic import Field, StrictInt, StrictStr, model_validator

from .common import AwareDateTime, CriterionId, NonEmptyString, RecordId, StrictModel


class PolicyVertical(StrEnum):
    BLC = "blc"
    AHP = "ahp"
    ARH = "arh"
    ISS = "iss"


class PolicyScope(StrEnum):
    SCHEME_WIDE = "scheme_wide"
    BLC = "blc"
    AHP = "ahp"
    ARH = "arh"
    ISS = "iss"


class PolicyClassification(StrEnum):
    MANDATORY_ELIGIBILITY = "mandatory_eligibility"
    PREFERENCE = "preference"
    PROJECT_CONDITION = "project_condition"
    ADMINISTRATIVE_PROCESS = "administrative_process"


class CriterionDisposition(StrEnum):
    UNRESOLVED = "unresolved"
    IMPLEMENTED = "implemented"
    NOT_APPLICABLE = "not_applicable"


class InventoryStatus(StrEnum):
    INCOMPLETE = "incomplete"
    COMPLETE = "complete"


class PolicyCriterion(StrictModel):
    criterion_id: CriterionId
    classification: PolicyClassification
    disposition: CriterionDisposition
    source_ids: list[RecordId] = Field(default_factory=list)
    rule_ids: list[RecordId] = Field(default_factory=list)
    not_applicable_reason: StrictStr | None = None
    reviewed_at: AwareDateTime | None = None
    reviewed_by: StrictStr | None = None

    @model_validator(mode="after")
    def validate_disposition_metadata(self) -> "PolicyCriterion":
        if len(self.source_ids) != len(set(self.source_ids)) or len(self.rule_ids) != len(set(self.rule_ids)):
            raise ValueError("criterion references must be unique")
        if self.disposition is CriterionDisposition.IMPLEMENTED and not self.rule_ids:
            raise ValueError("implemented criteria require rule_ids")
        if self.classification is not PolicyClassification.MANDATORY_ELIGIBILITY and self.rule_ids:
            raise ValueError("non-mandatory criteria cannot map to eligibility rules")
        if self.classification is not PolicyClassification.MANDATORY_ELIGIBILITY and self.disposition is CriterionDisposition.IMPLEMENTED:
            raise ValueError("non-mandatory criteria cannot be implemented as applicant eligibility rules")
        if self.disposition is not CriterionDisposition.IMPLEMENTED and self.rule_ids:
            raise ValueError("only implemented criteria may map to eligibility rules")
        if self.disposition is CriterionDisposition.NOT_APPLICABLE:
            if not self.not_applicable_reason or not self.not_applicable_reason.strip():
                raise ValueError("not-applicable criteria require a reason")
            if self.reviewed_at is None or not self.reviewed_by or not self.reviewed_by.strip():
                raise ValueError("not-applicable criteria require review metadata")
        elif self.not_applicable_reason is not None:
            raise ValueError("not_applicable_reason is only valid for not-applicable criteria")
        return self


class InventoryAttestation(StrictModel):
    version: StrictInt = Field(ge=1)
    scope: PolicyScope
    criteria_snapshot: list[PolicyCriterion]
    criteria_digest: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]
    attested_at: AwareDateTime
    attested_by: NonEmptyString

    @model_validator(mode="after")
    def validate_snapshot_digest(self) -> "InventoryAttestation":
        if self.criteria_digest != criteria_digest(self.criteria_snapshot):
            raise ValueError("attestation digest must match its criteria snapshot")
        return self


class PolicyScopeInventory(StrictModel):
    status: InventoryStatus = InventoryStatus.INCOMPLETE
    version: StrictInt = Field(default=1, ge=1)
    criteria: list[PolicyCriterion] = Field(default_factory=list)
    attestation_history: list[InventoryAttestation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_criteria(self) -> "PolicyScopeInventory":
        ids = [item.criterion_id for item in self.criteria]
        if len(ids) != len(set(ids)):
            raise ValueError("criterion IDs must be unique within an inventory scope")
        return self


class EligibilityPolicyInventory(StrictModel):
    scheme_wide: PolicyScopeInventory = Field(default_factory=PolicyScopeInventory)
    verticals: dict[PolicyVertical, PolicyScopeInventory] = Field(
        default_factory=lambda: {vertical: PolicyScopeInventory() for vertical in PolicyVertical}
    )


def criteria_digest(criteria: list[PolicyCriterion]) -> str:
    """Digest a canonical JSON representation for scope/version attestation binding."""
    payload = [item.model_dump(mode="json") for item in sorted(criteria, key=lambda item: item.criterion_id)]
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()
