import { useCallback, useEffect, useState } from "react";
import { PiggyBank, Plus, Trash2 } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ConfirmDialog, EmptyState, ErrorBanner, PageHeader, SkeletonCards } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatCurrency, getMonthBounds } from "../utils/formatters";

export default function BudgetsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";
  const bounds = getMonthBounds();

  const [budgets, setBudgets] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);

  const [form, setForm] = useState({
    name: "",
    category_id: "",
    period_type: "monthly",
    limit_amount: "",
    rollover_enabled: false,
    currency: user?.default_currency || "INR",
    start_date: bounds.start,
    end_date: bounds.end,
    alert_thresholds: "50,75,90,100",
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [bRes, cRes] = await Promise.all([api.get("/budgets"), api.get("/transactions/categories")]);
      setBudgets(bRes.data);
      setCategories(cRes.data.filter((c) => c.kind !== "income"));
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load budgets.");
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
      await api.post("/budgets", { ...form, category_id: form.category_id || null });
      addToast("Budget created", "success");
      setForm((f) => ({ ...f, name: "", limit_amount: "" }));
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || "Could not create budget", "error");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/budgets/${deleteTarget.id}`);
      addToast("Budget deleted", "info");
      setDeleteTarget(null);
      loadData();
    } catch {
      addToast("Delete failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Budget Management"
        subtitle="Configure category limits, rollover rules, and multi-threshold overspending alerts"
      />

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {!isDemo && (
        <form
          onSubmit={handleCreate}
          className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3"
        >
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
            <Plus className="w-4 h-4 text-emerald-600" /> Create Budget Rule
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              type="text"
              required
              placeholder="Budget Name (e.g. Dining Cap)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={form.category_id}
              onChange={(e) => setForm({ ...form, category_id: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="">All Expense Categories</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              value={form.period_type}
              onChange={(e) => setForm({ ...form, period_type: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="monthly">Monthly</option>
              <option value="weekly">Weekly</option>
              <option value="custom">Custom Range</option>
            </select>
            <input
              type="number"
              step="0.01"
              min="1"
              required
              placeholder="Limit Amount"
              value={form.limit_amount}
              onChange={(e) => setForm({ ...form, limit_amount: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="date"
              required
              value={form.start_date}
              onChange={(e) => setForm({ ...form, start_date: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="date"
              required
              value={form.end_date}
              onChange={(e) => setForm({ ...form, end_date: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="text"
              value={form.alert_thresholds}
              onChange={(e) => setForm({ ...form, alert_thresholds: e.target.value })}
              placeholder="Thresholds: 50,75,90,100"
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={form.rollover_enabled}
                onChange={(e) => setForm({ ...form, rollover_enabled: e.target.checked })}
              />
              Rollover prior surplus
            </label>
          </div>
          <button className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-sm font-medium">
            Save Budget
          </button>
        </form>
      )}

      {loading ? (
        <SkeletonCards count={3} />
      ) : budgets.length === 0 ? (
        <EmptyState
          icon={PiggyBank}
          title="No budgets configured"
          description="Set spending limits above to monitor real-time utilization and trigger alerts."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {budgets.map((b) => {
              const util = Number(b.utilization_percent);
              const barColor = util >= 100 ? "bg-rose-600" : util >= 75 ? "bg-amber-500" : "bg-emerald-500";
              return (
                <div
                  key={b.id}
                  className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <span className="text-[11px] uppercase tracking-wider font-semibold text-teal-600">
                        {b.period_type} • {b.category_name}
                      </span>
                      <h3 className="text-base font-bold text-slate-900 dark:text-white">{b.name}</h3>
                    </div>
                    {!isDemo && (
                      <button
                        onClick={() => setDeleteTarget(b)}
                        className="p-1 text-slate-400 hover:text-rose-600"
                        aria-label="Delete budget"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>

                  <div className="mt-4 flex justify-between text-xs text-slate-500">
                    <span>Spent: {formatCurrency(b.spent_amount, b.currency)}</span>
                    <span>Limit: {formatCurrency(b.effective_limit, b.currency)}</span>
                  </div>
                  <div className="mt-1.5 h-2.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                    <div className={`h-full ${barColor}`} style={{ width: `${Math.min(100, util)}%` }} />
                  </div>

                  <div className="mt-3 flex items-center justify-between text-xs">
                    <span className="font-semibold tabular-nums">{util.toFixed(1)}% utilized</span>
                    <span className={Number(b.remaining_amount) < 0 ? "text-rose-600 font-semibold" : "text-slate-500"}>
                      {Number(b.remaining_amount) < 0 ? "Over by " : "Remaining: "}
                      {formatCurrency(Math.abs(Number(b.remaining_amount)), b.currency)}
                    </span>
                  </div>

                  {b.triggered_thresholds?.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1">
                      {b.triggered_thresholds.map((t) => (
                        <span
                          key={t}
                          className="px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200"
                        >
                          {t}% Alert Triggered
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Budget Comparison</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={budgets.map((b) => ({
                    name: b.name,
                    limit: Number(b.effective_limit),
                    spent: Number(b.spent_amount),
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip formatter={(v) => formatCurrency(v, user?.default_currency || "INR")} />
                  <Legend />
                  <Bar dataKey="limit" name="Effective Limit" fill="#94A3B8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="spent" name="Actual Spent" fill="#0D9488" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Budget?"
        message="This removes the budget rule and its alert history."
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
