import React, { useState } from "react";
import { useTranslation } from "react-i18next";
import "../../i18n";
import {
  approveGeographicCoverage,
  fetchAdminGovernanceSnapshot,
  submitTownNotification,
} from "../../services/api";

export const AdminGovernancePanel: React.FC = () => {
  const { t } = useTranslation();
  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<{
    sources: Array<Record<string, unknown>>;
    geographyVersions: Array<Record<string, unknown>>;
    auditEvents: Array<Record<string, unknown>>;
  } | null>(null);

  const [datasetVersionId, setDatasetVersionId] = useState("");
  const [coverageComplete, setCoverageComplete] = useState(false);
  const [includesNotifications, setIncludesNotifications] = useState(false);
  const [rationale, setRationale] = useState("");
  const [approvalLoading, setApprovalLoading] = useState(false);
  const [approvalError, setApprovalError] = useState<string | null>(null);
  const [approvalResult, setApprovalResult] = useState<Record<string, unknown> | null>(null);

  const [notifNumber, setNotifNumber] = useState("");
  const [issuingAuthority, setIssuingAuthority] = useState("");
  const [stateOrUt, setStateOrUt] = useState("");
  const [publicationDate, setPublicationDate] = useState("");
  const [effectiveDate, setEffectiveDate] = useState("");
  const [townName, setTownName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [documentDigest, setDocumentDigest] = useState("");
  const [notifLoading, setNotifLoading] = useState(false);
  const [notifError, setNotifError] = useState<string | null>(null);
  const [notifications, setNotifications] = useState<Array<Record<string, unknown>>>([]);

  async function handleLoad(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const data = await fetchAdminGovernanceSnapshot(token.trim() || undefined);
      setSnapshot(data);
    } catch (err) {
      setSnapshot(null);
      setError(err instanceof Error ? err.message : "Failed to load governance data.");
    } finally {
      setLoading(false);
    }
  }

  async function handleCoverageApproval(e: React.FormEvent) {
    e.preventDefault();
    setApprovalLoading(true);
    setApprovalError(null);
    setApprovalResult(null);
    try {
      const res = await approveGeographicCoverage(
        datasetVersionId.trim(),
        {
          coverage_complete: coverageComplete,
          includes_subsequent_notifications: includesNotifications,
          rationale: rationale.trim(),
        },
        token.trim() || undefined,
      );
      setApprovalResult(res);
    } catch (err) {
      setApprovalError(err instanceof Error ? err.message : "Coverage approval failed.");
    } finally {
      setApprovalLoading(false);
    }
  }

  async function handleNotificationSubmit(e: React.FormEvent) {
    e.preventDefault();
    setNotifLoading(true);
    setNotifError(null);
    try {
      const res = await submitTownNotification(
        {
          notification_number: notifNumber.trim(),
          issuing_authority: issuingAuthority.trim(),
          state_or_ut: stateOrUt.trim(),
          publication_date: publicationDate.trim(),
          effective_date: effectiveDate.trim(),
          town_name: townName.trim(),
          source_url: sourceUrl.trim(),
          document_digest: documentDigest.trim() || null,
        },
        token.trim() || undefined,
      );
      setNotifications((prev) => {
        const id = String(res.notification_id ?? "");
        if (id && prev.some((item) => String(item.notification_id ?? "") === id)) {
          return prev;
        }
        return [res, ...prev];
      });
    } catch (err) {
      setNotifError(err instanceof Error ? err.message : "Town notification submission failed.");
    } finally {
      setNotifLoading(false);
    }
  }

  return (
    <section className="mx-auto max-w-4xl space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm" aria-label={t("governance.ariaLabel")}>
      <div>
        <h2 className="text-xl font-bold text-slate-900">{t("governance.title")}</h2>
        <p className="mt-1 text-sm text-slate-600">{t("governance.subtitle")}</p>

        <form onSubmit={handleLoad} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            type="password"
            placeholder={t("governance.tokenPlaceholder")}
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            aria-label={t("governance.tokenLabel")}
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {loading ? t("governance.loading") : t("governance.load")}
          </button>
        </form>

        {error && (
          <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {error}
          </div>
        )}

        {snapshot && (
          <div className="mt-6 grid gap-4 md:grid-cols-3">
            <div className="rounded-lg border border-slate-200 p-3">
              <h3 className="text-sm font-semibold text-slate-800">{t("governance.sources")} ({snapshot.sources.length})</h3>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <h3 className="text-sm font-semibold text-slate-800">{t("governance.geographyVersions")} ({snapshot.geographyVersions.length})</h3>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <h3 className="text-sm font-semibold text-slate-800">{t("governance.auditEvents")} ({snapshot.auditEvents.length})</h3>
            </div>
          </div>
        )}
      </div>

      <div className="border-t border-slate-200 pt-5">
        <h3 className="text-base font-semibold text-slate-900">{t("governance.coverageTitle")}</h3>
        <p className="mt-1 text-xs text-slate-600">{t("governance.coverageNote")}</p>
        <form onSubmit={handleCoverageApproval} className="mt-3 grid gap-3 sm:grid-cols-2">
          <input
            type="text"
            placeholder={t("governance.datasetVersionPlaceholder")}
            aria-label={t("governance.datasetVersionPlaceholder")}
            value={datasetVersionId}
            onChange={(e) => setDatasetVersionId(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            required
          />
          <input
            type="text"
            placeholder={t("governance.rationalePlaceholder")}
            aria-label={t("governance.rationalePlaceholder")}
            value={rationale}
            onChange={(e) => setRationale(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            required
          />
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={coverageComplete}
              onChange={(e) => setCoverageComplete(e.target.checked)}
            />
            {t("governance.coverageComplete")}
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={includesNotifications}
              onChange={(e) => setIncludesNotifications(e.target.checked)}
            />
            {t("governance.includesNotifications")}
          </label>
          <button
            type="submit"
            disabled={approvalLoading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60 sm:col-span-2"
          >
            {approvalLoading ? t("governance.submittingDecision") : t("governance.submitDecision")}
          </button>
        </form>
        {approvalError && (
          <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {approvalError}
          </div>
        )}
        {approvalResult && (
          <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
            {t("governance.decisionRecorded")} {String(approvalResult.dataset_version_id ?? datasetVersionId)}.
          </div>
        )}
      </div>

      <div className="border-t border-slate-200 pt-5">
        <h3 className="text-base font-semibold text-slate-900">{t("governance.notifTitle")}</h3>
        <p className="mt-1 text-xs text-slate-600">{t("governance.notifNote")}</p>
        <form onSubmit={handleNotificationSubmit} className="mt-3 grid gap-3 sm:grid-cols-2">
          <input type="text" placeholder={t("governance.notifNumber")} aria-label={t("governance.notifNumber")} value={notifNumber} onChange={(e) => setNotifNumber(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder={t("governance.issuingAuthority")} aria-label={t("governance.issuingAuthority")} value={issuingAuthority} onChange={(e) => setIssuingAuthority(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder={t("governance.stateOrUt")} aria-label={t("governance.stateOrUt")} value={stateOrUt} onChange={(e) => setStateOrUt(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder={t("governance.townName")} aria-label={t("governance.townName")} value={townName} onChange={(e) => setTownName(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder={`${t("governance.pubDate")} (YYYY-MM-DD)`} aria-label={t("governance.pubDate")} value={publicationDate} onChange={(e) => setPublicationDate(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder={`${t("governance.effDate")} (YYYY-MM-DD)`} aria-label={t("governance.effDate")} value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="url" placeholder={t("governance.sourceUrl")} aria-label={t("governance.sourceUrl")} value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder={t("governance.digest")} aria-label={t("governance.digest")} value={documentDigest} onChange={(e) => setDocumentDigest(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          <button
            type="submit"
            disabled={notifLoading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60 sm:col-span-2"
          >
            {notifLoading ? t("governance.submittingNotif") : t("governance.submitNotif")}
          </button>
        </form>
        {notifError && (
          <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {notifError}
          </div>
        )}
        {notifications.length > 0 && (
          <ul className="mt-4 space-y-2 text-xs text-slate-700">
            {notifications.map((n) => (
              <li key={String(n.notification_id)} className="rounded border border-slate-200 p-2">
                <strong>{String(n.town_name)}</strong> ({String(n.state_or_ut)}) — {String(n.notification_number)} · {t("governance.statusLabel")}: <span className="font-semibold uppercase">{String(n.verification_status ?? "unverified")}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
};
