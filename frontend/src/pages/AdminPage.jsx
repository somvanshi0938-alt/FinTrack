import { useCallback, useEffect, useState } from "react";
import { Cpu, Play, Server, ShieldCheck } from "lucide-react";
import { ErrorBanner, PageHeader, SkeletonCards, StatCard } from "../components/UIPrimitives";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatShortDate } from "../utils/formatters";

export default function AdminPage() {
  const { addToast } = useToast();
  const [health, setHealth] = useState(null);
  const [users, setUsers] = useState([]);
  const [models, setModels] = useState([]);
  const [mlMetrics, setMlMetrics] = useState(null);
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAdmin = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [hRes, uRes, mRes, metricRes, lRes] = await Promise.all([
        api.get("/admin/system-health"),
        api.get("/admin/users"),
        api.get("/admin/models"),
        api.get("/ml/categorizer-metrics"),
        api.get("/admin/audit-logs?limit=30"),
      ]);
      setHealth(hRes.data);
      setUsers(uRes.data);
      setModels(mRes.data);
      setMlMetrics(metricRes.data);
      setLogs(lRes.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Administrator access required.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAdmin();
  }, [loadAdmin]);

  const toggleUserActive = async (u) => {
    try {
      await api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active });
      addToast("User status updated", "success");
      loadAdmin();
    } catch (err) {
      addToast(err.response?.data?.detail || "Update failed", "error");
    }
  };

  const triggerWorker = async () => {
    try {
      const res = await api.post("/admin/jobs/run-recurring");
      addToast(`Background worker processed ${res.data.processed_occurrences} due items`, "success");
      loadAdmin();
    } catch {
      addToast("Worker execution failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Administration & Observability"
        subtitle="System health, ML model registry, user status governance, and immutable audit logs (private transaction data isolated)"
        actions={
          <button
            onClick={triggerWorker}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-xs font-semibold"
          >
            <Play className="w-3.5 h-3.5" /> Run Recurring Worker
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadAdmin} />}

      {loading ? (
        <SkeletonCards count={4} />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard label="Database" value={health?.database || "-"} icon={Server} tone="positive" />
            <StatCard label="Cache Backend" value={health?.cache_backend || "-"} icon={Cpu} />
            <StatCard label="Registered Users" value={String(health?.total_users || 0)} icon={ShieldCheck} />
            <StatCard
              label="ML Categorizer F1"
              value={mlMetrics?.test_f1_macro ? `${(mlMetrics.test_f1_macro * 100).toFixed(2)}%` : "N/A"}
              subtitle={mlMetrics?.selected_algorithm}
              tone="positive"
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm overflow-x-auto">
              <h2 className="text-sm font-semibold mb-3">User Management</h2>
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <th className="pb-2">User</th>
                    <th className="pb-2">Role</th>
                    <th className="pb-2">Status</th>
                    <th className="pb-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2">
                        <p className="font-medium">{u.full_name}</p>
                        <p className="text-slate-400">{u.email}</p>
                      </td>
                      <td className="py-2 capitalize">{u.role}</td>
                      <td className="py-2">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                            u.is_active ? "bg-emerald-100 text-emerald-800" : "bg-rose-100 text-rose-800"
                          }`}
                        >
                          {u.is_active ? "Active" : "Disabled"}
                        </span>
                      </td>
                      <td className="py-2 text-right">
                        <button onClick={() => toggleUserActive(u)} className="text-teal-600 hover:underline font-medium">
                          {u.is_active ? "Disable" : "Enable"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm overflow-x-auto">
              <h2 className="text-sm font-semibold mb-3">Registered ML Model Versions</h2>
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <th className="pb-2">Version</th>
                    <th className="pb-2">Algorithm</th>
                    <th className="pb-2 text-right">Accuracy</th>
                    <th className="pb-2 text-right">Macro F1</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {models.map((m) => (
                    <tr key={m.id}>
                      <td className="py-2 font-medium">{m.version}</td>
                      <td className="py-2">{m.algorithm}</td>
                      <td className="py-2 text-right tabular-nums">{(m.accuracy * 100).toFixed(2)}%</td>
                      <td className="py-2 text-right tabular-nums">{(m.f1_macro * 100).toFixed(2)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm overflow-x-auto">
            <h2 className="text-sm font-semibold mb-3">Audit Logs</h2>
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <th className="pb-2">Time</th>
                  <th className="pb-2">Action</th>
                  <th className="pb-2">Role</th>
                  <th className="pb-2">Resource</th>
                  <th className="pb-2">Status</th>
                  <th className="pb-2">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 text-slate-500 whitespace-nowrap">{formatShortDate(l.created_at)}</td>
                    <td className="py-2 font-medium">{l.action}</td>
                    <td className="py-2">{l.actor_role}</td>
                    <td className="py-2">{l.resource_type}</td>
                    <td className="py-2">{l.status}</td>
                    <td className="py-2 text-slate-400">{l.ip_address}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
