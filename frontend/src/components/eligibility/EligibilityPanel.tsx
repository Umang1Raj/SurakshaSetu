import React, { useState } from "react";
import { evaluateSchemeEligibility } from "../../services/api";
import type { EligibilityEvaluationResponse, EligibilityEvaluationRequest } from "../../types/eligibility";
import type { EligibilityCriterion } from "../../types/schemes";

interface EligibilityPanelProps {
  schemeId: string;
  rules: EligibilityCriterion[];
}

export const EligibilityPanel: React.FC<EligibilityPanelProps> = ({ schemeId, rules }) => {
  const [vertical, setVertical] = useState<"blc" | "ahp" | "arh" | "iss">("blc");
  const [values, setValues] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<EligibilityEvaluationResponse | null>(null);

  if (rules.length === 0) {
    return null;
  }

  const uniqueFields = Array.from(
    new Map(
      rules.map((r) => [
        r.field.replace(/^applicant\./, ""),
        {
          factId: r.field.replace(/^applicant\./, ""),
          fieldType: r.field_type,
          label: r.field.replace(/^applicant\./, "").replace(/_/g, " "),
        },
      ])
    ).values()
  );

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const facts: EligibilityEvaluationRequest["facts"] = {};
      for (const f of uniqueFields) {
        const raw = values[f.factId];
        if (raw === undefined || raw === "") continue;
        let parsed: boolean | number | string = raw;
        if (f.fieldType === "boolean") {
          parsed = raw === "true";
        } else if (f.fieldType === "integer" || f.fieldType === "number") {
          const num = Number(raw);
          if (Number.isNaN(num)) {
            setError(`Please enter a valid number for ${f.factId}.`);
            setLoading(false);
            return;
          }
          parsed = num;
        }
        facts[f.factId] = { fact_id: f.factId, value: parsed };
      }

      const res = await evaluateSchemeEligibility(schemeId, { vertical, facts });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Eligibility check failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="mt-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm" aria-label="Eligibility Assessment">
      <h3 className="text-lg font-semibold text-slate-900">Check Preliminary Eligibility</h3>
      <p className="mt-1 text-sm text-slate-600">
        Self-declared inputs are evaluated deterministically by the backend. Preliminary checks do not guarantee government approval.
      </p>

      <form onSubmit={handleSubmit} className="mt-4 space-y-4">
        <div>
          <label htmlFor="eligibility-vertical" className="block text-sm font-medium text-slate-700">
            Scheme Vertical
          </label>
          <select
            id="eligibility-vertical"
            value={vertical}
            onChange={(e) => setVertical(e.target.value as "blc" | "ahp" | "arh" | "iss")}
            className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="blc">BLC — Beneficiary-Led Construction</option>
            <option value="ahp">AHP — Affordable Housing in Partnership</option>
            <option value="arh">ARH — Affordable Rental Housing</option>
            <option value="iss">ISS — Interest Subsidy Scheme</option>
          </select>
        </div>

        {uniqueFields.map((f) => (
          <div key={f.factId}>
            <label htmlFor={`fact-${f.factId}`} className="block text-sm font-medium text-slate-700">
              {f.label}
            </label>
            {f.fieldType === "boolean" ? (
              <select
                id={`fact-${f.factId}`}
                value={values[f.factId] ?? ""}
                onChange={(e) => setValues((prev) => ({ ...prev, [f.factId]: e.target.value }))}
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
                value={values[f.factId] ?? ""}
                onChange={(e) => setValues((prev) => ({ ...prev, [f.factId]: e.target.value }))}
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            )}
          </div>
        ))}

        <button
          type="submit"
          disabled={loading}
          className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
        >
          {loading ? "Evaluating..." : "Evaluate Eligibility"}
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
            <span className="text-sm font-bold uppercase tracking-wide text-slate-900">
              Outcome: {result.outcome.toUpperCase()}
            </span>
            <span className="rounded bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-800">
              {result.authoritative ? "Authoritative" : "Non-Authoritative / Preliminary"}
            </span>
          </div>
          {result.issues.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-xs text-amber-800">
              {result.issues.map((iss, idx) => (
                <li key={`${iss.record_id}-${idx}`}>
                  {iss.record_type} ({iss.record_id}): {iss.reason_code}
                </li>
              ))}
            </ul>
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
