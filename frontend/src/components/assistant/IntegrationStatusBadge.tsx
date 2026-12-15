import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { fetchIntegrationStatus } from "../../services/api";
import type { IntegrationStatusResponse, ServiceHealthState } from "../../types/integrations";

export const IntegrationStatusBadge: React.FC = () => {
  const { t } = useTranslation();
  const [status, setStatus] = useState<IntegrationStatusResponse | null>(null);
  const [failed, setFailed] = useState(false);

  function labelForState(state: ServiceHealthState): string {
    switch (state) {
      case "CONFIGURED_AND_HEALTHY":
        return t("assistant.stateHealthy");
      case "CONFIGURED_BUT_UNAVAILABLE":
        return t("assistant.stateUnavailable");
      case "NOT_CONFIGURED":
        return t("assistant.stateNotConfigured");
    }
  }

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
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600" aria-label={t("assistant.statusAria")}>
        {t("assistant.statusFailed")}
      </div>
    );
  }

  if (!status) {
    return (
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500" aria-label={t("assistant.statusAria")}>
        {t("assistant.statusChecking")}
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700" aria-label={t("assistant.statusAria")}>
      <div className="font-semibold text-slate-800">{t("assistant.statusTitle")}</div>
      <div className="mt-1 flex flex-wrap gap-3">
        <span>{t("assistant.aiReasoning")}: <strong>{labelForState(status.ai_reasoning)}</strong></span>
        <span>{t("assistant.ragRetrieval")}: <strong>{labelForState(status.rag)}</strong></span>
        <span>{t("assistant.languageServices")}: <strong>{labelForState(status.language)}</strong></span>
      </div>
    </div>
  );
};
