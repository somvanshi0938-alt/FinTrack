import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert } from "lucide-react";
import { EmptyState, ErrorBanner, PageHeader, SkeletonCards } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatCurrency, formatShortDate } from "../utils/formatters";

export default function AnomaliesPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";

  const [anomalies, setAnomalies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState("");

  const loadAnomalies = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/anomalies");
      setAnomalies(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load anomaly records.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  const runScan = async () => {
    setScanning(true);
    try {
      const res = await api.post("/anomalies/scan");
      setAnomalies(res.data);
      addToast(`Anomaly scan complete (${res.data.length} records)`, "success");
    } catch (err) {
      addToast(err.response?.data?.detail || "Scan failed", "error");
    } finally {
      setScanning(false);
    }
  };

  const markStatus = async (id, review_status) => {
    try {
      await api.patch(`/anomalies/${id}/review`, { review_status });
      addToast(`Marked as ${review_status}`, "success");
      loadAnomalies();
    } catch {
      addToast("Could not update status", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Anomaly Detection System"
        subtitle="Isolation Forest, IQR fences, and rule-based unusual spending detection"
        actions={
          !isDemo && (
            <button
              onClick={runScan}
              disabled={scanning}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-xs font-semibold hover:opacity-90 disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${scanning ? "animate-spin" : ""}`} />
              {scanning ? "Scanning..." : "Run Anomaly Scan"}
            </button>
          )
        }
      />

      <div className="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 text-xs text-amber-900 dark:text-amber-200 flex items-center gap-2.5">
        <ShieldAlert className="w-4 h-4 shrink-0" />
        <span>
          Statistical anomalies highlight unusual amounts, category spikes, or potential duplicate charges for human
          review. Flagged entries are not automatically classified as fraud.
        </span>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadAnomalies} />}

      {loading ? (
        <SkeletonCards count={3} />
      ) : anomalies.length === 0 ? (
        <EmptyState
          icon={AlertTriangle}
          title="No unusual transactions flagged"
          description="Click 'Run Anomaly Scan' after recording at least 5 expense transactions."
        />
      ) : (
        <div className="space-y-3">
          {anomalies.map((a) => (
            <div
              key={a.id}
              className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            >
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold uppercase ${
                      a.review_status === "flagged"
                        ? "bg-rose-100 text-rose-800 dark:bg-rose-950 dark:text-rose-200"
                        : "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200"
                    }`}
                  >
                    {a.review_status}
                  </span>
                  <span className="text-xs font-medium text-teal-600">{a.detection_method}</span>
                  <span className="text-xs text-slate-400">Score: {a.anomaly_score}</span>
                </div>
                <p className="text-sm font-semibold text-slate-900 dark:text-white">
                  {a.description} — {formatCurrency(a.amount, user?.default_currency || "INR")}
                </p>
                <p className="text-xs text-slate-600 dark:text-slate-300">{a.reason}</p>
                <p className="text-[11px] text-slate-400">
                  {a.merchant || "Unknown"} • {formatShortDate(a.transaction_date)}
                </p>
              </div>

              {!isDemo && (
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={() => markStatus(a.id, "normal")}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Mark Normal
                  </button>
                  <button
                    onClick={() => markStatus(a.id, "reviewed")}
                    className="px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-slate-800 text-white text-xs font-medium"
                  >
                    Reviewed
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
