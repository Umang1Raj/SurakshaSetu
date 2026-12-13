import React, { useState } from "react";
import { fetchAdminGovernanceSnapshot } from "../../services/api";

export const AdminGovernancePanel: React.FC = () => {
  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<{
    sources: Array<Record<string, unknown>>;
    geographyVersions: Array<Record<string, unknown>>;
    auditEvents: Array<Record<string, unknown>>;
  } | null>(null);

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

  return (
    <section className="mx-auto max-w-4xl rounded-xl border border-slate-200 bg-white p-6 shadow-sm" aria-label="Administrative Governance">
      <h2 className="text-xl font-bold text-slate-900">Administrative Policy & Geography Governance</h2>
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
    </section>
  );
};
