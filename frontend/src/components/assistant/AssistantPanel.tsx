import React, { useState } from "react";
import { queryAssistant } from "../../services/api";
import type { AssistantQueryResponse } from "../../types/integrations";
import { IntegrationStatusBadge } from "./IntegrationStatusBadge";

interface AssistantPanelProps {
  initialSchemeId?: string;
  eligibilitySummary?: {
    schemeId: string;
    outcome: string;
    authoritative: boolean;
  } | null;
}

interface ChatTurn {
  id: string;
  question: string;
  response: AssistantQueryResponse | null;
  error: string | null;
}

const EXAMPLE_QUESTIONS = [
  "What are the income limits for PMAY-U 2.0?",
  "What documents are needed to apply?",
  "What does an UNKNOWN eligibility result mean?",
];

export const AssistantPanel: React.FC<AssistantPanelProps> = ({
  initialSchemeId = "",
  eligibilitySummary = null,
}) => {
  const [question, setQuestion] = useState("");
  const [schemeId, setSchemeId] = useState(initialSchemeId);
  const [loading, setLoading] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([]);

  async function submitQuestion(qText: string) {
    const trimmed = qText.trim();
    if (!trimmed) return;
    setLoading(true);
    const turnId = `${Date.now()}-${turns.length}`;
    try {
      const res = await queryAssistant({
        question: trimmed,
        scheme_id: schemeId.trim() || null,
      });
      setTurns((prev) => [...prev, { id: turnId, question: trimmed, response: res, error: null }]);
      setQuestion("");
    } catch (err) {
      setTurns((prev) => [
        ...prev,
        {
          id: turnId,
          question: trimmed,
          response: null,
          error: err instanceof Error ? err.message : "Assistant request failed.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void submitQuestion(question);
  }

  return (
    <section
      className="mx-auto max-w-4xl space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      aria-label="Beneficiary AI Assistant"
    >
      <div>
        <h2 className="text-xl font-bold text-slate-900">Scheme Assistant (Explanatory Only)</h2>
        <p className="mt-1 text-sm text-slate-600">
          Ask questions about schemes or eligibility results. Explanations are grounded in retrieved sources and never determine eligibility.
        </p>
      </div>

      <IntegrationStatusBadge />

      {eligibilitySummary && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-800">
          <div>
            Current Eligibility Result for <strong>{eligibilitySummary.schemeId}</strong>:{" "}
            <strong className="uppercase">{eligibilitySummary.outcome}</strong> (
            {eligibilitySummary.authoritative ? "Authoritative" : "Preliminary / Non-authoritative"})
          </div>
          <button
            type="button"
            onClick={() =>
              void submitQuestion(
                `Explain my ${eligibilitySummary.outcome.toUpperCase()} eligibility result for ${eligibilitySummary.schemeId}.`,
              )
            }
            disabled={loading}
            className="mt-2 rounded border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-60"
          >
            Explain This Eligibility Result
          </button>
        </div>
      )}

      {turns.length === 0 && (
        <div className="rounded-lg border border-dashed border-slate-300 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Try asking</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {EXAMPLE_QUESTIONS.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => setQuestion(ex)}
                className="rounded-full border border-slate-300 bg-slate-50 px-3 py-1 text-xs text-slate-700 hover:bg-slate-100"
              >
                {ex}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="space-y-4" aria-live="polite">
        {turns.map((turn) => (
          <div key={turn.id} className="space-y-2 rounded-lg border border-slate-200 p-4">
            <div className="text-sm font-semibold text-slate-900">You: {turn.question}</div>

            {turn.error && (
              <div role="alert" className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">
                {turn.error}
                <button
                  type="button"
                  onClick={() => void submitQuestion(turn.question)}
                  className="ml-3 underline"
                >
                  Retry
                </button>
              </div>
            )}

            {turn.response && (
              <div className="space-y-2 text-sm text-slate-800">
                {turn.response.explanation_available && turn.response.answer ? (
                  <p>{turn.response.answer}</p>
                ) : (
                  <div className="rounded border border-amber-200 bg-amber-50 p-3 text-amber-900">
                    Assistant explanation is currently unavailable. Please review retrieved sources or use deterministic scheme search.
                  </div>
                )}

                {turn.response.limitations.length > 0 && (
                  <ul className="list-disc pl-5 text-xs text-amber-800">
                    {turn.response.limitations.map((lim, idx) => (
                      <li key={idx}>{lim}</li>
                    ))}
                  </ul>
                )}

                {turn.response.citations.length > 0 && (
                  <div className="pt-2">
                    <div className="text-xs font-semibold uppercase text-slate-500">Sources</div>
                    <ul className="mt-1 space-y-1 text-xs">
                      {turn.response.citations.map((c) => (
                        <li key={c.source_id} className="flex flex-wrap items-center gap-2">
                          <a href={c.url} target="_blank" rel="noreferrer" className="text-emerald-700 underline">
                            {c.title}
                          </a>
                          {c.page_number != null && <span>(p. {c.page_number})</span>}
                          <span
                            className={`rounded px-1.5 py-0.5 text-[11px] font-semibold uppercase ${
                              c.verification_status === "verified"
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-amber-100 text-amber-900"
                            }`}
                          >
                            {c.verification_status}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="space-y-3 border-t border-slate-200 pt-4">
        <div className="flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            aria-label="Optional Scheme ID"
            placeholder="Optional Scheme ID (e.g. SCH-IN-PMAYU2-0001)"
            value={schemeId}
            onChange={(e) => setSchemeId(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm sm:w-64"
          />
          <input
            type="text"
            aria-label="Ask a question"
            placeholder="Ask about a scheme or eligibility condition..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            required
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
          >
            {loading ? "Asking..." : "Ask Assistant"}
          </button>
        </div>
      </form>
    </section>
  );
};
