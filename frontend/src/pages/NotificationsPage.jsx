import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";
import { EmptyState, ErrorBanner, PageHeader, SkeletonCards } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatShortDate } from "../utils/formatters";

export default function NotificationsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";

  const [notifications, setNotifications] = useState([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/notifications", { params: { unread_only: unreadOnly } });
      setNotifications(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load notifications.");
    } finally {
      setLoading(false);
    }
  }, [unreadOnly]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  const markRead = async (id) => {
    try {
      await api.post(`/notifications/${id}/read`);
      loadNotifications();
    } catch {
      addToast("Action failed", "error");
    }
  };

  const markAllRead = async () => {
    try {
      await api.post("/notifications/read-all");
      addToast("All notifications marked as read", "success");
      loadNotifications();
    } catch {
      addToast("Action failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Notification Center"
        subtitle="Budget threshold alerts, upcoming recurring payments, anomaly flags, and import statuses"
        actions={
          <div className="flex items-center gap-3">
            <label className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
              <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />
              Unread only
            </label>
            {!isDemo && (
              <button
                onClick={markAllRead}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-xs font-medium"
              >
                <CheckCheck className="w-3.5 h-3.5" /> Mark all read
              </button>
            )}
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadNotifications} />}

      {loading ? (
        <SkeletonCards count={2} />
      ) : notifications.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="You're all caught up"
          description="Alerts from budget thresholds, recurring reminders, CSV imports, and anomalies appear here."
        />
      ) : (
        <div className="space-y-2.5">
          {notifications.map((n) => (
            <div
              key={n.id}
              className={`bg-white dark:bg-slate-900 border rounded-xl p-4 flex items-start justify-between gap-4 ${
                n.is_read
                  ? "border-slate-200 dark:border-slate-800 opacity-75"
                  : "border-emerald-300 dark:border-emerald-800 shadow-sm"
              }`}
            >
              <div>
                <div className="flex items-center gap-2">
                  {!n.is_read && <span className="w-2 h-2 rounded-full bg-emerald-500" />}
                  <span className="text-[11px] uppercase tracking-wider font-semibold text-teal-600">
                    {n.notification_type.replace(/_/g, " ")}
                  </span>
                  <span className="text-[11px] text-slate-400">{formatShortDate(n.created_at)}</span>
                </div>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-white mt-0.5">{n.title}</h3>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">{n.message}</p>
              </div>
              {!isDemo && !n.is_read && (
                <button
                  onClick={() => markRead(n.id)}
                  className="text-xs font-medium text-teal-600 hover:underline shrink-0"
                >
                  Mark read
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
