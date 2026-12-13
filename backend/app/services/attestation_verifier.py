"""Server-side policy attestation verification for authoritative eligibility evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from sqlalchemy.orm import Session

from app.db.policy_review_repository import PolicyReviewRepository
from app.schemas.knowledge_base import (
    CriterionDisposition,
    EligibilityRuleRecord,
    InventoryStatus,
    PolicyClassification,
    PolicyScope,
    PolicyVertical,
    RuleVerificationStatus,
    SchemeRecord,
    SourceRecord,
    SourceVerificationStatus,
)
from app.schemas.knowledge_base.policy_inventory import criteria_digest
from app.services.policy_review_service import (
    WorkflowState,
    compute_policy_bundle_digest,
    compute_rule_digests,
    compute_source_digests,
)


@dataclass(frozen=True, slots=True)
class AttestationVerificationResult:
    valid: bool
    attestation_id: str | None = None
    reason_code: str | None = None
    message: str | None = None


class AttestationVerifier(Protocol):
    """Trusted server-side interface for verifying scheme scope attestations."""

    def verify(
        self,
        scheme: SchemeRecord,
        scope: PolicyScope,
        rules: Sequence[EligibilityRuleRecord],
        sources: Sequence[SourceRecord],
    ) -> AttestationVerificationResult:
        ...


class DatabaseAttestationVerifier:
    """Verifies active database-backed PolicyAttestationORM records and digests."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def verify(
        self,
        scheme: SchemeRecord,
        scope: PolicyScope,
        rules: Sequence[EligibilityRuleRecord],
        sources: Sequence[SourceRecord],
    ) -> AttestationVerificationResult:
        scope_inv = (
            scheme.policy_inventory.scheme_wide
            if scope is PolicyScope.SCHEME_WIDE
            else scheme.policy_inventory.verticals.get(PolicyVertical(scope.value))
        )
        if scope_inv is None or scope_inv.status is not InventoryStatus.COMPLETE:
            return AttestationVerificationResult(
                valid=False,
                reason_code="policy_inventory_incomplete",
                message="Policy inventory scope is missing or incomplete.",
            )

        unresolved = [
            c.criterion_id
            for c in scope_inv.criteria
            if c.classification is PolicyClassification.MANDATORY_ELIGIBILITY
            and c.disposition is CriterionDisposition.UNRESOLVED
        ]
        if unresolved:
            return AttestationVerificationResult(
                valid=False,
                reason_code="policy_criterion_unresolved",
                message="Unresolved mandatory criteria remain in scope.",
            )

        repo = PolicyReviewRepository(self.session)
        attestations = repo.list_attestations(scheme.scheme_id, scope=scope.value)
        active = [a for a in attestations if a.is_active and a.invalidated_at is None]
        if len(active) != 1:
            return AttestationVerificationResult(
                valid=False,
                reason_code="missing_or_ambiguous_attestation",
                message="No single active attestation exists for scheme scope.",
            )
        att = active[0]

        if att.scheme_id != scheme.scheme_id or att.scope != scope.value:
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="attestation_scope_mismatch",
                message="Attestation scheme or scope mismatch.",
            )
        if att.policy_version != scope_inv.version:
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="attestation_version_mismatch",
                message="Attestation version does not match current inventory version.",
            )

        sub = repo.get_submission(att.submission_id)
        if sub is None or sub.state != WorkflowState.ATTESTED.value:
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="submission_not_attested",
                message="Backing submission is missing or not in ATTESTED state.",
            )
        if (
            not att.reviewer_subject_id
            or not att.approver_subject_id
            or att.reviewer_subject_id == att.approver_subject_id
            or att.reviewer_subject_id == sub.author_subject_id
            or att.approver_subject_id == sub.author_subject_id
        ):
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="separation_of_duties_violated",
                message="Attestation violates author/reviewer/approver separation of duties.",
            )

        expected_rule_ids = {
            rid
            for c in scope_inv.criteria
            if c.classification is PolicyClassification.MANDATORY_ELIGIBILITY
            and c.disposition is CriterionDisposition.IMPLEMENTED
            for rid in c.rule_ids
        }
        rules_by_id = {r.rule_id: r for r in rules}
        if not expected_rule_ids.issubset(set(rules_by_id)):
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="missing_mapped_rules",
                message="Mapped rules are missing from evaluation inputs.",
            )
        relevant_rules = [rules_by_id[rid] for rid in sorted(expected_rule_ids)]
        if any(r.verification_status is not RuleVerificationStatus.REVIEWED for r in relevant_rules):
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="rule_not_reviewed",
                message="One or more mapped rules are not reviewed.",
            )

        req_source_ids = set(scheme.source_ids)
        for c in scope_inv.criteria:
            if c.classification is PolicyClassification.MANDATORY_ELIGIBILITY:
                req_source_ids.update(c.source_ids)
        for r in relevant_rules:
            req_source_ids.update(r.source_ids)
        sources_by_id = {s.source_id: s for s in sources}
        if not req_source_ids.issubset(set(sources_by_id)):
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="missing_required_sources",
                message="Required sources are missing from evaluation inputs.",
            )
        relevant_sources = [sources_by_id[sid] for sid in sorted(req_source_ids)]
        if any(s.verification_status is not SourceVerificationStatus.VERIFIED for s in relevant_sources):
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="source_not_verified",
                message="One or more required sources are not verified.",
            )

        current_snapshot = [
            c.model_dump(mode="json") for c in sorted(scope_inv.criteria, key=lambda item: item.criterion_id)
        ]
        if current_snapshot != att.criteria_snapshot:
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="criteria_snapshot_mismatch",
                message="Policy criteria changed since attestation.",
            )

        current_src_digs = compute_source_digests(relevant_sources)
        current_rule_digs = compute_rule_digests(relevant_rules)
        current_bundle_dig = compute_policy_bundle_digest(
            scheme_id=scheme.scheme_id,
            scope=scope.value,
            policy_version=scope_inv.version,
            criteria_dig=criteria_digest(scope_inv.criteria),
            source_digests=current_src_digs,
            rule_digests=current_rule_digs,
            scheme_validity=scheme.validity.model_dump(mode="json"),
        )
        if (
            current_bundle_dig != att.policy_digest
            or current_src_digs != att.source_digests
            or current_rule_digs != att.rule_digests
        ):
            return AttestationVerificationResult(
                valid=False,
                attestation_id=att.attestation_id,
                reason_code="attestation_digest_mismatch",
                message="Policy, rule, or source digests do not match active attestation.",
            )

        return AttestationVerificationResult(valid=True, attestation_id=att.attestation_id)


class StaticTestAttestationVerifier:
    """Explicit test-only verifier that fails closed if invoked outside test mode."""

    def __init__(self, *, environment: str, valid: bool = True, attestation_id: str = "ATT-TEST") -> None:
        self.environment = environment
        self.valid = valid
        self.attestation_id = attestation_id

    def verify(
        self,
        scheme: SchemeRecord,
        scope: PolicyScope,
        rules: Sequence[EligibilityRuleRecord],
        sources: Sequence[SourceRecord],
    ) -> AttestationVerificationResult:
        if self.environment != "test":
            return AttestationVerificationResult(
                valid=False,
                reason_code="test_verifier_forbidden_in_production",
                message="Test attestation verifier cannot be used outside test environment.",
            )
        return AttestationVerificationResult(
            valid=self.valid,
            attestation_id=self.attestation_id if self.valid else None,
            reason_code=None if self.valid else "test_verifier_rejected",
        )
