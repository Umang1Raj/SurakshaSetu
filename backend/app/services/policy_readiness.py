"""Deterministic policy and vertical readiness reporting service."""

from __future__ import annotations

from typing import Sequence

from pydantic import Field, StrictBool, StrictInt, StrictStr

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
from app.schemas.knowledge_base.common import StrictModel


class ScopeReadinessReport(StrictModel):
    scope: StrictStr
    inventory_status: StrictStr
    total_criteria: StrictInt = Field(ge=0)
    mandatory_criteria: StrictInt = Field(ge=0)
    implemented_mandatory_criteria: StrictInt = Field(ge=0)
    unresolved_mandatory_criteria: StrictInt = Field(ge=0)
    missing_rule_mappings: list[StrictStr] = Field(default_factory=list)
    unreviewed_rules: list[StrictStr] = Field(default_factory=list)
    unverified_sources: list[StrictStr] = Field(default_factory=list)
    attested: StrictBool = False
    ready_for_authoritative_evaluation: StrictBool = False
    blocking_reasons: list[StrictStr] = Field(default_factory=list)


class SchemeReadinessReport(StrictModel):
    scheme_id: StrictStr
    scheme_verification_status: StrictStr
    source_count: StrictInt = Field(ge=0)
    verified_source_count: StrictInt = Field(ge=0)
    rule_count: StrictInt = Field(ge=0)
    reviewed_rule_count: StrictInt = Field(ge=0)
    scopes: list[ScopeReadinessReport] = Field(default_factory=list)
    ready_for_authoritative_evaluation: StrictBool = False


def assess_scheme_readiness(
    scheme: SchemeRecord,
    rules: Sequence[EligibilityRuleRecord],
    sources: Sequence[SourceRecord],
    *,
    attestation_verifier: object | None = None,
) -> SchemeReadinessReport:
    """Report actual policy, source, rule, and attestation readiness without fabricating approvals."""
    rules_by_id = {r.rule_id: r for r in rules}
    sources_by_id = {s.source_id: s for s in sources}
    scope_reports: list[ScopeReadinessReport] = []

    scope_pairs: list[tuple[PolicyScope, object]] = [
        (PolicyScope.SCHEME_WIDE, scheme.policy_inventory.scheme_wide),
    ] + [
        (PolicyScope(v.value), inv)
        for v, inv in scheme.policy_inventory.verticals.items()
    ]

    for scope, inv in scope_pairs:
        mandatory = [c for c in inv.criteria if c.classification is PolicyClassification.MANDATORY_ELIGIBILITY]
        implemented = [c for c in mandatory if c.disposition is CriterionDisposition.IMPLEMENTED]
        unresolved = [c for c in mandatory if c.disposition is CriterionDisposition.UNRESOLVED]
        mapped_rule_ids = {rid for c in implemented for rid in c.rule_ids}
        missing_rules = sorted(rid for rid in mapped_rule_ids if rid not in rules_by_id)
        unreviewed_rules = sorted(
            rid for rid in mapped_rule_ids
            if rid in rules_by_id and rules_by_id[rid].verification_status is not RuleVerificationStatus.REVIEWED
        )
        req_sources = set(scheme.source_ids)
        for c in mandatory:
            req_sources.update(c.source_ids)
        for rid in mapped_rule_ids:
            if rid in rules_by_id:
                req_sources.update(rules_by_id[rid].source_ids)
        unverified_sources = sorted(
            sid for sid in req_sources
            if sid not in sources_by_id or sources_by_id[sid].verification_status is not SourceVerificationStatus.VERIFIED
        )

        blocking: list[str] = []
        if inv.status is not InventoryStatus.COMPLETE:
            blocking.append("inventory_incomplete")
        if unresolved:
            blocking.append(f"unresolved_mandatory_criteria:{len(unresolved)}")
        if missing_rules:
            blocking.append(f"missing_rule_mappings:{len(missing_rules)}")
        if unreviewed_rules:
            blocking.append(f"unreviewed_rules:{len(unreviewed_rules)}")
        if unverified_sources:
            blocking.append(f"unverified_sources:{len(unverified_sources)}")

        attested = False
        if attestation_verifier is not None and not blocking:
            res = attestation_verifier.verify(scheme, scope, rules, sources)  # type: ignore[attr-defined]
            attested = bool(res.valid)
            if not attested:
                blocking.append(res.reason_code or "attestation_invalid")
        elif attestation_verifier is None:
            blocking.append("attestation_not_verified")

        scope_reports.append(
            ScopeReadinessReport(
                scope=scope.value,
                inventory_status=inv.status.value,
                total_criteria=len(inv.criteria),
                mandatory_criteria=len(mandatory),
                implemented_mandatory_criteria=len(implemented),
                unresolved_mandatory_criteria=len(unresolved),
                missing_rule_mappings=missing_rules,
                unreviewed_rules=unreviewed_rules,
                unverified_sources=unverified_sources,
                attested=attested,
                ready_for_authoritative_evaluation=(len(blocking) == 0 and attested),
                blocking_reasons=blocking,
            )
        )

    return SchemeReadinessReport(
        scheme_id=scheme.scheme_id,
        scheme_verification_status=scheme.verification_status.value,
        source_count=len(sources),
        verified_source_count=sum(1 for s in sources if s.verification_status is SourceVerificationStatus.VERIFIED),
        rule_count=len(rules),
        reviewed_rule_count=sum(1 for r in rules if r.verification_status is RuleVerificationStatus.REVIEWED),
        scopes=scope_reports,
        ready_for_authoritative_evaluation=all(s.ready_for_authoritative_evaluation for s in scope_reports),
    )
