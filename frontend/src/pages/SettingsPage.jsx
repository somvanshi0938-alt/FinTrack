import { useState } from "react";
import { Download, Trash2 } from "lucide-react";
import { ConfirmDialog, PageHeader } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";

export default function SettingsPage() {
  const { user, preferences, setPreferences, refreshUser, logout, toggleTheme } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [currency, setCurrency] = useState(user?.default_currency || "INR");
  const [confirmDelete, setConfirmDelete] = useState(false);

  const saveProfile = async (e) => {
    e.preventDefault();
    try {
      await api.patch("/auth/me", { full_name: fullName, default_currency: currency });
      await refreshUser();
      addToast("Profile updated", "success");
    } catch (err) {
      addToast(err.response?.data?.detail || "Update failed", "error");
    }
  };

  const togglePref = async (key) => {
    const updated = { ...preferences, [key]: !preferences[key] };
    setPreferences(updated);
    try {
      await api.patch("/auth/preferences", { [key]: updated[key] });
      addToast("Preferences saved", "success");
    } catch {
      addToast("Could not update preference", "error");
    }
  };

  const exportAccountData = async () => {
    try {
      const res = await api.get("/auth/export", { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "fintrackk_account_export.json";
      a.click();
      URL.revokeObjectURL(url);
      addToast("Data export downloaded", "success");
    } catch {
      addToast("Export failed", "error");
    }
  };

  const deleteAccount = async () => {
    try {
      await api.delete("/auth/me");
      addToast("Account permanently deleted", "info");
      await logout();
    } catch (err) {
      addToast(err.response?.data?.detail || "Deletion failed", "error");
    }
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <PageHeader title="Account Settings & Privacy" subtitle="Manage profile, currency defaults, notifications, and data portability" />

      <form
        onSubmit={saveProfile}
        className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4"
      >
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Profile Details</h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-slate-500 mb-1">Full Name</label>
            <input
              type="text"
              disabled={isDemo}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-500 mb-1">Default Currency</label>
            <select
              disabled={isDemo}
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="INR">INR (₹)</option>
              <option value="USD">USD ($)</option>
              <option value="EUR">EUR (€)</option>
            </select>
          </div>
        </div>
        {!isDemo && (
          <button className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-sm font-medium">
            Save Profile
          </button>
        )}
      </form>

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Appearance & Alert Preferences</h2>
        <div className="flex items-center justify-between py-2 border-b border-slate-100 dark:border-slate-800">
          <span className="text-sm">Dark Mode Interface</span>
          <button
            type="button"
            onClick={toggleTheme}
            className="px-3 py-1 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium"
          >
            Current: {preferences?.theme || "light"}
          </button>
        </div>
        {[
          ["notify_budget_alerts", "Budget utilization alerts"],
          ["notify_recurring", "Upcoming recurring payment reminders"],
          ["notify_anomalies", "Unusual transaction anomaly alerts"],
          ["notify_goals", "Savings goal achievement alerts"],
          ["notify_imports", "CSV statement import completion notices"],
        ].map(([key, label]) => (
          <label key={key} className="flex items-center justify-between py-1.5 text-sm cursor-pointer">
            <span>{label}</span>
            <input
              type="checkbox"
              disabled={isDemo}
              checked={Boolean(preferences?.[key])}
              onChange={() => togglePref(key)}
            />
          </label>
        ))}
      </div>

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Data Export & Account Deletion</h2>
          <p className="text-xs text-slate-500 mt-0.5">Download a complete JSON backup of your accounts, ledger, and budgets.</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={exportAccountData}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium"
          >
            <Download className="w-3.5 h-3.5" /> Export JSON
          </button>
          {!isDemo && (
            <button
              onClick={() => setConfirmDelete(true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-rose-600 text-white text-xs font-medium hover:bg-rose-700"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete Account
            </button>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmDelete}
        title="Permanently Delete Account?"
        message="This will erase all your accounts, transactions, budgets, goals, and sessions irreversibly."
        confirmLabel="Delete Forever"
        onConfirm={deleteAccount}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
}
