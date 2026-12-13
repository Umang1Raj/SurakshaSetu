import React, { useEffect, useState } from "react";
import { fetchIntegrationStatus } from "../../services/api";
import type { IntegrationStatusResponse, ServiceHealthState } from "../../types/integrations";

function labelForState(state: ServiceHealthState): string {
  switch (state) {
    case "CONFIGURED_AND_HEALTHY":
      return "Healthy";
    case "CONFIGURED_BUT_UNAVAILABLE":
      return "Unavailable";
    case "NOT_CONFIGURED":
      return "Not configured";
  }
}

export const IntegrationStatusBadge: React.FC = () => {
  const [status, setStatus] = useState<IntegrationStatusResponse | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetchIntegrationStatus(controller.signal)
      .then((res) => setStatus(res))
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, []);

  if (failed) {
    return (
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600" aria-label="Optional Service Status">
        Optional AI &amp; voice services status could not be loaded. Scheme search and eligibility checks remain available.
      </div>
    );
  }

  if (!status) {
    return (
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500" aria-label="Optional Service Status">
        Checking optional service status...
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700" aria-label="Optional Service Status">
      <div className="font-semibold text-slate-800">Optional Service Status</div>
      <div className="mt-1 flex flex-wrap gap-3">
        <span>AI Reasoning: <strong>{labelForState(status.ai_reasoning)}</strong></span>
        <span>RAG Retrieval: <strong>{labelForState(status.rag)}</strong></span>
        <span>Language Services: <strong>{labelForState(status.language)}</strong></span>
      </div>
    </div>
  );
};
