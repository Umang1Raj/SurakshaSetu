import React, { useState } from "react";
import { useTranslation } from "react-i18next";
import "../../i18n";
import { evaluateSchemeEligibility } from "../../services/api";
import type {
  EligibilityEvaluationResponse,
  EligibilityEvaluationRequest,
  EligibilityGateIssue,
} from "../../types/eligibility";
import type { EligibilityCriterion, SchemeVerificationStatus } from "../../types/schemes";

const INDIAN_STATES_AND_UTS = [
  "Andhra Pradesh",
  "Arunachal Pradesh",
  "Assam",
  "Bihar",
  "Chhattisgarh",
  "Goa",
  "Gujarat",
  "Haryana",
  "Himachal Pradesh",
  "Jharkhand",
  "Karnataka",
  "Kerala",
  "Madhya Pradesh",
  "Maharashtra",
  "Manipur",
  "Meghalaya",
  "Mizoram",
  "Nagaland",
  "Odisha",
  "Punjab",
  "Rajasthan",
  "Sikkim",
  "Tamil Nadu",
  "Telangana",
  "Tripura",
  "Uttar Pradesh",
  "Uttarakhand",
  "West Bengal",
  "Andaman and Nicobar Islands",
  "Chandigarh",
  "Dadra and Nagar Haveli and Daman and Diu",
  "Delhi",
  "Jammu and Kashmir",
  "Ladakh",
  "Lakshadweep",
  "Puducherry",
];

const ISSUE_CATEGORY_MAP: Record<string, string> = {
  missing_fact: "Missing applicant information",
  missing_applicant_fact: "Missing applicant information",
  missing_required_fact: "Missing applicant information",
  unverified_source: "Unverified policy conditions",
  unverified_rule: "Unverified policy conditions",
  unverified_scheme: "Unverified policy conditions",
  source_unverified: "Unverified policy conditions",
  missing_evidence: "Missing supporting evidence",
  unverified_evidence: "Missing supporting evidence",
  stale_evidence: "Missing supporting evidence",
  policy_inventory_incomplete: "Conflicting or incomplete scheme rules",
  missing_attestation: "Conflicting or incomplete scheme rules",
  invalid_group_operator: "Conflicting or incomplete scheme rules",
  mixed_criterion_group: "Conflicting or incomplete scheme rules",
};

function groupIssues(issues: EligibilityGateIssue[]): Array<[string, EligibilityGateIssue[]]> {
  const groups = new Map<string, EligibilityGateIssue[]>();
  for (const iss of issues) {
    const category = ISSUE_CATEGORY_MAP[iss.reason_code] ?? "Other assessment issues";
    const list = groups.get(category) ?? [];
    list.push(iss);
    groups.set(category, list);
  }
  return Array.from(groups.entries());
}

interface EligibilityPanelProps {
  schemeId: string;
  rules: EligibilityCriterion[];
  verificationStatus?: SchemeVerificationStatus;
  eligibilityEnabled?: boolean;
}

export const EligibilityPanel: React.FC<EligibilityPanelProps> = ({
  schemeId,
  rules,
  verificationStatus,
  eligibilityEnabled = true,
}) => {
  const { t } = useTranslation();
  const [vertical, setVertical] = useState<"blc" | "ahp" | "arh" | "iss">("blc");
  const [values, setValues] = useState<Record<string, string>>({});
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<EligibilityEvaluationResponse | null>(null);

  const isReviewed = verificationStatus === undefined || verificationStatus === "reviewed";
  const hasRules = rules.length > 0;
  const canEvaluate = eligibilityEnabled && isReviewed && hasRules;
  const usesPmayVerticals = schemeId.startsWith("SCH-IN-PMAYU2-");

  if (!canEvaluate) {
    const reasonKey = !eligibilityEnabled
      ? "eligibility.unavailableDisabled"
      : !isReviewed
        ? "eligibility.unavailablePendingReview"
        : "eligibility.unavailableNoRules";

    return (
      <section className="mt-6 rounded-xl border border-amber-200 bg-amber-50/70 p-5" aria-label="Eligibility Assessment">
        <h3 className="text-lg font-semibold text-slate-900">{t("eligibility.title")}</h3>
        <p className="mt-2 text-sm text-slate-700">{t(reasonKey)}</p>
        <p className="mt-1 text-xs text-slate-600">{t("eligibility.unavailableGuidance")}</p>
      </section>
    );
  }

  const uniqueFields = Array.from(
    new Map(
      rules.map((r) => [
        r.field.replace(/^applicant\./, ""),
        {
          factId: r.field.replace(/^applicant\./, ""),
          fieldType: r.field_type,
          label: (() => {
            const text = r.field.replace(/^applicant\./, "").replace(/_/g, " ");
            return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
          })(),
        },
      ])
    ).values()
  );

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setResult(null);

    const nextFieldErrors: Record<string, string> = {};
    const facts: EligibilityEvaluationRequest["facts"] = {};

    for (const f of uniqueFields) {
      const raw = (values[f.factId] ?? "").trim();
      const isAge = f.factId === "age" || f.factId === "age_years";
      const isResidencyException = f.factId === "residency_exception";

      if (raw === "") continue;

      if (isAge) {
        if (!/^\d+$/.test(raw)) {
          nextFieldErrors[f.factId] = t("eligibility.ageError");
          continue;
        }
        const ageNum = Number(raw);
        if (ageNum < 0 || ageNum > 120) {
          nextFieldErrors[f.factId] = t("eligibility.ageError");
          continue;
        }
        facts[f.factId] = { fact_id: f.factId, value: ageNum };
        continue;
      }

      if (isResidencyException && raw.length > 200) {
        nextFieldErrors[f.factId] = "Residency exception must be 200 characters or fewer.";
        continue;
      }

      let parsed: boolean | number | string = raw;
      if (f.fieldType === "boolean") {
        parsed = raw === "true";
      } else if (f.fieldType === "integer" || f.fieldType === "number") {
        const num = Number(raw);
        if (Number.isNaN(num)) {
          nextFieldErrors[f.factId] = `Please enter a valid number for ${f.label}.`;
          continue;
        }
        parsed = num;
      }
      facts[f.factId] = { fact_id: f.factId, value: parsed };
    }

    setFieldErrors(nextFieldErrors);
    if (Object.keys(nextFieldErrors).length > 0) {
      return;
    }

    setLoading(true);
    try {
      const res = await evaluateSchemeEligibility(schemeId, { vertical, facts });
      setResult(res);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "";
      if (msg.includes("503")) {
        setError(t("eligibility.serviceUnavailableError"));
      } else {
        setError(t("eligibility.evaluationError"));
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm" aria-label="Eligibility Assessment">
      <h3 className="text-lg font-semibold text-slate-900">{t("eligibility.title")}</h3>
      <p className="mt-1 text-sm text-slate-600">
        {t("eligibility.subtitle")}
      </p>

      <form onSubmit={handleSubmit} className="mt-4 space-y-4">
        {usesPmayVerticals && (
          <div>
            <label htmlFor="eligibility-vertical" className="block text-sm font-medium text-slate-700">
              {t("eligibility.verticalLabel")}
            </label>
            <select
              id="eligibility-vertical"
              value={vertical}
              onChange={(e) => {
                setResult(null);
                setError(null);
                setVertical(e.target.value as "blc" | "ahp" | "arh" | "iss");
              }}
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="blc">BLC — Beneficiary-Led Construction</option>
              <option value="ahp">AHP — Affordable Housing in Partnership</option>
              <option value="arh">ARH — Affordable Rental Housing</option>
              <option value="iss">ISS — Interest Subsidy Scheme</option>
            </select>
          </div>
        )}

        {uniqueFields.map((f) => {
          const isState = f.factId === "state_of_residence" || f.factId === "state";
          const isResidencyException = f.factId === "residency_exception";
          const fieldError = fieldErrors[f.factId];

          return (
            <div key={f.factId}>
              <label htmlFor={`fact-${f.factId}`} className="block text-sm font-medium text-slate-700">
                {f.label}
              </label>
              {isResidencyException && (
                <p className="mt-0.5 text-xs text-slate-500">
                  Enter any applicable residency exception specified in the scheme guidelines.
                </p>
              )}
              {isState ? (
                <select
                  id={`fact-${f.factId}`}
                  value={values[f.factId] ?? ""}
                  onChange={(e) => {
                    setResult(null);
                    setError(null);
                    setFieldErrors((prev) => ({ ...prev, [f.factId]: "" }));
                    setValues((prev) => ({ ...prev, [f.factId]: e.target.value }));
                  }}
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">Select your state or union territory</option>
                  {INDIAN_STATES_AND_UTS.map((st) => (
                    <option key={st} value={st}>
                      {st}
                    </option>
                  ))}
                </select>
              ) : f.fieldType === "boolean" ? (
                <select
                  id={`fact-${f.factId}`}
                  value={values[f.factId] ?? ""}
                  onChange={(e) => {
                    setResult(null);
                    setError(null);
                    setFieldErrors((prev) => ({ ...prev, [f.factId]: "" }));
                    setValues((prev) => ({ ...prev, [f.factId]: e.target.value }));
                  }}
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">Select...</option>
                  <option value="true">Yes</option>
                  <option value="false">No</option>
                </select>
              ) : (
                <input
                  id={`fact-${f.factId}`}
                  type={f.fieldType === "integer" || f.fieldType === "number" ? "number" : "text"}
                  step={f.factId === "age" || f.factId === "age_years" ? "1" : undefined}
                  value={values[f.factId] ?? ""}
                  onChange={(e) => {
                    setResult(null);
                    setError(null);
                    setFieldErrors((prev) => ({ ...prev, [f.factId]: "" }));
                    setValues((prev) => ({ ...prev, [f.factId]: e.target.value }));
                  }}
                  className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              )}
              {fieldError && (
                <p role="alert" className="mt-1 text-xs text-red-700">
                  {fieldError}
                </p>
              )}
            </div>
          );
        })}

        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
        >
          {loading ? t("eligibility.evaluating") : t("eligibility.submit")}
        </button>
      </form>

      {error && (
        <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {result && (
        <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4" data-testid="eligibility-result">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-base font-bold uppercase tracking-wide text-slate-900">
              {t("eligibility.outcome")}: {result.outcome.toUpperCase()}
            </span>
            <span className="rounded bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-800">
              {result.authoritative ? t("eligibility.authoritative") : t("eligibility.preliminary")}
            </span>
          </div>
          <p className="mt-2 text-xs text-slate-700">
            {result.outcome === "pass"
              ? t("eligibility.passSummary")
              : result.outcome === "fail"
                ? t("eligibility.failSummary")
                : t("eligibility.unknownSummary")}
          </p>
          {result.issues.length > 0 && (
            <details className="mt-3 text-xs text-amber-900">
              <summary className="cursor-pointer font-medium">
                View detailed assessment ({result.issues.length} {result.issues.length === 1 ? "issue" : "issues"})
              </summary>
              <div className="mt-2 space-y-2">
                {groupIssues(result.issues).map(([groupName, groupItems]) => (
                  <div key={groupName}>
                    <div className="font-semibold text-slate-800">{groupName}</div>
                    <ul className="list-disc pl-5">
                      {groupItems.map((iss, idx) => (
                        <li key={`${iss.record_id}-${idx}`}>
                          {iss.record_type} ({iss.record_id}): {iss.reason_code}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </details>
          )}
          {result.scheme_result && (
            <div className="mt-3 space-y-1 text-xs text-slate-700">
              {result.scheme_result.group_results.map((g) => (
                <div key={g.group_id}>
                  Group <strong>{g.group_id}</strong>: {g.outcome.toUpperCase()} ({g.reason_code})
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  );
};
