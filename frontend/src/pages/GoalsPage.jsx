import { useCallback, useEffect, useState } from "react";
import { Plus, Trash2, TrendingUp } from "lucide-react";
import { ConfirmDialog, EmptyState, ErrorBanner, PageHeader, SkeletonCards } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatCurrency, formatShortDate } from "../utils/formatters";

export default function GoalsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";

  const [goals, setGoals] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [contribGoal, setContribGoal] = useState(null);
  const [contribForm, setContribForm] = useState({ account_id: "", amount: "", note: "" });

  const [form, setForm] = useState({
    name: "",
    category: "Emergency Fund",
    target_amount: "",
    currency: user?.default_currency || "INR",
    target_date: "",
    notes: "",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [gRes, aRes] = await Promise.all([api.get("/goals"), api.get("/accounts")]);
      setGoals(gRes.data);
      setAccounts(aRes.data);
      if (aRes.data.length) {
        setContribForm((c) => ({ ...c, account_id: c.account_id || aRes.data[0].id }));
      }
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load savings goals.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post("/goals", form);
      addToast("Savings goal created", "success");
      setForm((f) => ({ ...f, name: "", target_amount: "", notes: "" }));
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || "Could not create goal", "error");
    }
  };

  const handleContribute = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/goals/${contribGoal.id}/contributions`, {
        ...contribForm,
        account_id: contribForm.account_id || null,
      });
      addToast("Contribution recorded", "success");
      setContribGoal(null);
      setContribForm((c) => ({ ...c, amount: "", note: "" }));
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || "Contribution failed", "error");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/goals/${deleteTarget.id}`);
      addToast("Goal deleted", "info");
      setDeleteTarget(null);
      loadData();
    } catch {
      addToast("Delete failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Savings Goals"
        subtitle="Track emergency reserves, purchases, and education milestones without double-counting expenses"
      />

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {!isDemo && (
        <form
          onSubmit={handleCreate}
          className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3"
        >
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
            <Plus className="w-4 h-4 text-emerald-600" /> Add Savings Goal
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              type="text"
              required
              placeholder="Goal Name (e.g. Emergency Fund)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="Emergency Fund">Emergency Fund</option>
              <option value="Laptop Purchase">Laptop Purchase</option>
              <option value="Higher Education">Higher Education</option>
              <option value="Vacation">Vacation</option>
              <option value="Vehicle Purchase">Vehicle Purchase</option>
            </select>
            <input
              type="number"
              step="0.01"
              min="1"
              required
              placeholder="Target Amount"
              value={form.target_amount}
              onChange={(e) => setForm({ ...form, target_amount: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="date"
              required
              value={form.target_date}
              onChange={(e) => setForm({ ...form, target_date: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
          </div>
          <button className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-sm font-medium">
            Create Goal
          </button>
        </form>
      )}

      {loading ? (
        <SkeletonCards count={3} />
      ) : goals.length === 0 ? (
        <EmptyState
          icon={TrendingUp}
          title="No savings goals yet"
          description="Create your first target milestone above to calculate monthly contribution pacing."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {goals.map((g) => (
            <div
              key={g.id}
              className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3"
            >
              <div className="flex items-start justify-between">
                <div>
                  <span className="text-[11px] uppercase tracking-wider font-semibold text-teal-600">{g.category}</span>
                  <h3 className="text-base font-bold text-slate-900 dark:text-white">{g.name}</h3>
                  <p className="text-xs text-slate-500">Target Date: {formatShortDate(g.target_date)}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold capitalize ${
                      g.status === "completed"
                        ? "bg-emerald-100 text-emerald-800"
                        : "bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300"
                    }`}
                  >
                    {g.status}
                  </span>
                  {!isDemo && (
                    <button onClick={() => setDeleteTarget(g)} className="p-1 text-slate-400 hover:text-rose-600">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>

              <div className="flex justify-between text-xs">
                <span>Saved: {formatCurrency(g.current_amount, g.currency)}</span>
                <span>Target: {formatCurrency(g.target_amount, g.currency)}</span>
              </div>
              <div className="h-2.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-emerald-500" style={{ width: `${Math.min(100, Number(g.progress_percent))}%` }} />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 dark:text-slate-300">
                <span>Progress: {Number(g.progress_percent).toFixed(1)}%</span>
                <span>Est. Monthly Needed: {formatCurrency(g.estimated_monthly_contribution, g.currency)}</span>
              </div>
              <p className="text-[10px] text-slate-400">{g.disclaimer}</p>

              {!isDemo && g.status !== "completed" && (
                <button
                  onClick={() => setContribGoal(g)}
                  className="px-3 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-medium hover:bg-teal-700"
                >
                  + Add Contribution
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {contribGoal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={handleContribute}
            className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl max-w-md w-full p-5 space-y-3 shadow-xl"
          >
            <h3 className="text-base font-semibold">Contribute to {contribGoal.name}</h3>
            <select
              value={contribForm.account_id}
              onChange={(e) => setContribForm({ ...contribForm, account_id: e.target.value })}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="">Optional Source Account</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <input
              type="number"
              step="0.01"
              min="1"
              required
              placeholder="Contribution Amount"
              value={contribForm.amount}
              onChange={(e) => setContribForm({ ...contribForm, amount: e.target.value })}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="text"
              placeholder="Note (Optional)"
              value={contribForm.note}
              onChange={(e) => setContribForm({ ...contribForm, note: e.target.value })}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setContribGoal(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300 text-sm"
              >
                Cancel
              </button>
              <button className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-sm font-medium">
                Save Contribution
              </button>
            </div>
          </form>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Savings Goal?"
        message="This deletes the goal and its contribution log."
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
