import React, { useState } from "react";
import {
  approveGeographicCoverage,
  fetchAdminGovernanceSnapshot,
  submitTownNotification,
} from "../../services/api";

export const AdminGovernancePanel: React.FC = () => {
  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<{
    sources: Array<Record<string, unknown>>;
    geographyVersions: Array<Record<string, unknown>>;
    auditEvents: Array<Record<string, unknown>>;
  } | null>(null);

  // Geographic coverage approval state
  const [datasetVersionId, setDatasetVersionId] = useState("");
  const [coverageComplete, setCoverageComplete] = useState(false);
  const [includesNotifications, setIncludesNotifications] = useState(false);
  const [rationale, setRationale] = useState("");
  const [approvalLoading, setApprovalLoading] = useState(false);
  const [approvalError, setApprovalError] = useState<string | null>(null);
  const [approvalResult, setApprovalResult] = useState<Record<string, unknown> | null>(null);

  // Town notification intake state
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
    <section className="mx-auto max-w-4xl space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm" aria-label="Administrative Governance">
      <div>
        <h2 className="text-xl font-bold text-slate-900">Administrative Policy &amp; Geography Governance</h2>
        <p className="mt-1 text-sm text-slate-600">
          Protected by backend OIDC/JWT verification. Bearer tokens are held in memory only and never persisted to browser storage.
        </p>

        <form onSubmit={handleLoad} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            type="password"
            placeholder="Optional Bearer JWT (leave blank to verify deny-by-default)"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            aria-label="Bearer Token"
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {loading ? "Loading..." : "Load Governance Data"}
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
              <h3 className="text-sm font-semibold text-slate-800">Sources ({snapshot.sources.length})</h3>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <h3 className="text-sm font-semibold text-slate-800">Geography Versions ({snapshot.geographyVersions.length})</h3>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <h3 className="text-sm font-semibold text-slate-800">Audit Events ({snapshot.auditEvents.length})</h3>
            </div>
          </div>
        )}
      </div>

      <div className="border-t border-slate-200 pt-5">
        <h3 className="text-base font-semibold text-slate-900">Geographic Coverage Approval</h3>
        <p className="mt-1 text-xs text-slate-600">Requires POLICY_APPROVER or POLICY_ADMIN role. Denied by default.</p>
        <form onSubmit={handleCoverageApproval} className="mt-3 grid gap-3 sm:grid-cols-2">
          <input
            type="text"
            placeholder="Dataset Version ID"
            aria-label="Dataset Version ID"
            value={datasetVersionId}
            onChange={(e) => setDatasetVersionId(e.target.value)}
            className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            required
          />
          <input
            type="text"
            placeholder="Approval rationale"
            aria-label="Approval Rationale"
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
            Coverage Complete
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={includesNotifications}
              onChange={(e) => setIncludesNotifications(e.target.checked)}
            />
            Includes Subsequent Notifications
          </label>
          <button
            type="submit"
            disabled={approvalLoading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60 sm:col-span-2"
          >
            {approvalLoading ? "Submitting Approval..." : "Submit Coverage Decision"}
          </button>
        </form>
        {approvalError && (
          <div role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {approvalError}
          </div>
        )}
        {approvalResult && (
          <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
            Coverage decision recorded for {String(approvalResult.dataset_version_id ?? datasetVersionId)}.
          </div>
        )}
      </div>

      <div className="border-t border-slate-200 pt-5">
        <h3 className="text-base font-semibold text-slate-900">Town Notification Intake</h3>
        <p className="mt-1 text-xs text-slate-600">All submitted notifications start UNVERIFIED and do not alter eligibility outcomes.</p>
        <form onSubmit={handleNotificationSubmit} className="mt-3 grid gap-3 sm:grid-cols-2">
          <input type="text" placeholder="Notification Number" aria-label="Notification Number" value={notifNumber} onChange={(e) => setNotifNumber(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder="Issuing Authority" aria-label="Issuing Authority" value={issuingAuthority} onChange={(e) => setIssuingAuthority(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder="State or UT" aria-label="State or UT" value={stateOrUt} onChange={(e) => setStateOrUt(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder="Town Name" aria-label="Town Name" value={townName} onChange={(e) => setTownName(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder="Publication Date (YYYY-MM-DD)" aria-label="Publication Date" value={publicationDate} onChange={(e) => setPublicationDate(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder="Effective Date (YYYY-MM-DD)" aria-label="Effective Date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="url" placeholder="Source URL" aria-label="Source URL" value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input type="text" placeholder="Optional SHA-256 Digest" aria-label="Document Digest" value={documentDigest} onChange={(e) => setDocumentDigest(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          <button
            type="submit"
            disabled={notifLoading}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60 sm:col-span-2"
          >
            {notifLoading ? "Submitting Notification..." : "Submit Town Notification"}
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
                <strong>{String(n.town_name)}</strong> ({String(n.state_or_ut)}) — {String(n.notification_number)} · Status: <span className="font-semibold uppercase">{String(n.verification_status ?? "unverified")}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
};
