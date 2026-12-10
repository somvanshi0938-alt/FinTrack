import { useCallback, useEffect, useState } from "react";
import { CalendarClock, Play, Plus, Trash2 } from "lucide-react";
import { ConfirmDialog, EmptyState, ErrorBanner, PageHeader, SkeletonCards, StatCard } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatCurrency, formatShortDate } from "../utils/formatters";

export default function SubscriptionsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";

  const [rules, setRules] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);

  const [form, setForm] = useState({
    account_id: "",
    category_id: "",
    name: "",
    merchant: "",
    subscription_type: "ott",
    amount: "",
    currency: user?.default_currency || "INR",
    frequency: "monthly",
    next_payment_date: new Date().toISOString().slice(0, 10),
    auto_record_ledger: false,
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [rRes, aRes, cRes] = await Promise.all([
        api.get("/subscriptions"),
        api.get("/accounts"),
        api.get("/transactions/categories"),
      ]);
      setRules(rRes.data);
      setAccounts(aRes.data);
      setCategories(cRes.data);
      if (aRes.data.length) setForm((f) => ({ ...f, account_id: f.account_id || aRes.data[0].id }));
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load subscriptions.");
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
      await api.post("/subscriptions", { ...form, category_id: form.category_id || null });
      addToast("Recurring payment added", "success");
      setForm((f) => ({ ...f, name: "", merchant: "", amount: "" }));
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || "Could not create subscription", "error");
    }
  };

  const toggleActive = async (rule) => {
    try {
      await api.patch(`/subscriptions/${rule.id}`, { is_active: !rule.is_active });
      addToast(rule.is_active ? "Subscription paused" : "Subscription activated", "info");
      loadData();
    } catch {
      addToast("Update failed", "error");
    }
  };

  const processDue = async () => {
    try {
      const res = await api.post("/subscriptions/process-due");
      addToast(`Idempotent sync completed (${res.data.processed_occurrences} processed)`, "success");
      loadData();
    } catch {
      addToast("Sync failed", "error");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/subscriptions/${deleteTarget.id}`);
      addToast("Subscription deleted", "info");
      setDeleteTarget(null);
      loadData();
    } catch {
      addToast("Delete failed", "error");
    }
  };

  const activeRules = rules.filter((r) => r.is_active);
  const monthlyTotal = activeRules.reduce((s, r) => s + Number(r.monthly_equivalent), 0);
  const annualTotal = activeRules.reduce((s, r) => s + Number(r.annual_equivalent), 0);
  const curr = user?.default_currency || "INR";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Subscriptions & Recurring Payments"
        subtitle="Track OTT, internet, mobile, rent, EMI, and software commitments with idempotent scheduling"
        actions={
          !isDemo && (
            <button
              onClick={processDue}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
            >
              <Play className="w-3.5 h-3.5" /> Process Due Rules
            </button>
          )
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard label="Active Subscriptions" value={String(activeRules.length)} icon={CalendarClock} />
        <StatCard label="Monthly Equivalent" value={formatCurrency(monthlyTotal, curr)} tone="neutral" />
        <StatCard label="Annual Commitment" value={formatCurrency(annualTotal, curr)} tone="negative" />
      </div>

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {!isDemo && (
        <form
          onSubmit={handleCreate}
          className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3"
        >
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
            <Plus className="w-4 h-4 text-emerald-600" /> Add Recurring Commitment
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <input
              type="text"
              required
              placeholder="Name (e.g. Netflix UHD)"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={form.subscription_type}
              onChange={(e) => setForm({ ...form, subscription_type: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="ott">OTT Streaming</option>
              <option value="internet">Internet / Broadband</option>
              <option value="mobile">Mobile Recharge</option>
              <option value="rent">Rent</option>
              <option value="emi">EMI Payment</option>
              <option value="software">Software</option>
              <option value="insurance">Insurance</option>
              <option value="other">Other</option>
            </select>
            <input
              type="number"
              step="0.01"
              min="1"
              required
              placeholder="Amount"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={form.frequency}
              onChange={(e) => setForm({ ...form, frequency: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="weekly">Weekly</option>
              <option value="monthly">Monthly</option>
              <option value="quarterly">Quarterly</option>
              <option value="annual">Annual</option>
            </select>
            <select
              required
              value={form.account_id}
              onChange={(e) => setForm({ ...form, account_id: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="">Account</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
            <select
              value={form.category_id}
              onChange={(e) => setForm({ ...form, category_id: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="">Category (Optional)</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <input
              type="date"
              required
              value={form.next_payment_date}
              onChange={(e) => setForm({ ...form, next_payment_date: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={form.auto_record_ledger}
                onChange={(e) => setForm({ ...form, auto_record_ledger: e.target.checked })}
              />
              Auto-record ledger entry on due date
            </label>
          </div>
          <button className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-sm font-medium">
            Save Subscription
          </button>
        </form>
      )}

      {loading ? (
        <SkeletonCards count={2} />
      ) : rules.length === 0 ? (
        <EmptyState
          icon={CalendarClock}
          title="No recurring payments tracked"
          description="Add subscriptions, rent, or EMIs above to monitor upcoming renewals."
        />
      ) : (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-sm overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs text-slate-500 uppercase">
              <tr>
                <th className="p-3 text-left">Name</th>
                <th className="p-3 text-left">Type / Frequency</th>
                <th className="p-3 text-left">Next Date</th>
                <th className="p-3 text-right">Amount</th>
                <th className="p-3 text-right">Monthly Eq.</th>
                <th className="p-3 text-center">Status</th>
                {!isDemo && <th className="p-3 text-right">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {rules.map((r) => (
                <tr key={r.id}>
                  <td className="p-3 font-medium text-slate-900 dark:text-white">{r.name}</td>
                  <td className="p-3 text-xs text-slate-500 uppercase">
                    {r.subscription_type} • {r.frequency}
                  </td>
                  <td className="p-3 text-xs">
                    {formatShortDate(r.next_payment_date)}
                    {r.due_soon && (
                      <span className="ml-2 px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-semibold">
                        Due Soon
                      </span>
                    )}
                  </td>
                  <td className="p-3 text-right tabular-nums font-semibold">{formatCurrency(r.amount, r.currency)}</td>
                  <td className="p-3 text-right tabular-nums text-xs text-slate-500">
                    {formatCurrency(r.monthly_equivalent, r.currency)}
                  </td>
                  <td className="p-3 text-center">
                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                        r.is_active ? "bg-emerald-100 text-emerald-800" : "bg-slate-200 text-slate-700"
                      }`}
                    >
                      {r.is_active ? "Active" : "Paused"}
                    </span>
                  </td>
                  {!isDemo && (
                    <td className="p-3 text-right space-x-2">
                      <button
                        onClick={() => toggleActive(r)}
                        className="text-xs font-medium text-teal-600 hover:underline"
                      >
                        {r.is_active ? "Pause" : "Resume"}
                      </button>
                      <button onClick={() => setDeleteTarget(r)} className="text-slate-400 hover:text-rose-600">
                        <Trash2 className="w-4 h-4 inline" />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Recurring Rule?"
        message="This stops tracking future occurrences for this subscription."
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
