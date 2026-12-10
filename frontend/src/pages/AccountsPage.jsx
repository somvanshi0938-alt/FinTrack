import { useCallback, useEffect, useState } from "react";
import { Archive, ArrowLeftRight, CheckCircle, Download, Plus, Scale, Wallet } from "lucide-react";
import { EmptyState, ErrorBanner, PageHeader, SkeletonCards } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatCurrency, formatShortDate } from "../utils/formatters";

export default function AccountsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";

  const [accounts, setAccounts] = useState([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [newAcc, setNewAcc] = useState({
    name: "",
    account_type: "bank",
    currency: user?.default_currency || "INR",
    institution: "",
    opening_balance: "0.00",
  });
  const [transfer, setTransfer] = useState({
    from_account_id: "",
    to_account_id: "",
    amount: "",
    description: "Internal transfer",
  });
  const [reconcileTarget, setReconcileTarget] = useState(null);
  const [actualBalance, setActualBalance] = useState("");

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/accounts", { params: { include_archived: includeArchived } });
      setAccounts(res.data);
      if (res.data.length >= 2 && !transfer.from_account_id) {
        setTransfer((t) => ({
          ...t,
          from_account_id: res.data[0].id,
          to_account_id: res.data[1].id,
        }));
      }
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load accounts.");
    } finally {
      setLoading(false);
    }
  }, [includeArchived]);

  useEffect(() => {
    loadAccounts();
  }, [loadAccounts]);

  const handleCreateAccount = async (e) => {
    e.preventDefault();
    try {
      await api.post("/accounts", newAcc);
      addToast("Account created", "success");
      setNewAcc({ name: "", account_type: "bank", currency: user?.default_currency || "INR", institution: "", opening_balance: "0.00" });
      loadAccounts();
    } catch (err) {
      addToast(err.response?.data?.detail || "Could not create account", "error");
    }
  };

  const handleTransfer = async (e) => {
    e.preventDefault();
    try {
      await api.post("/accounts/transfers", transfer);
      addToast("Atomic transfer completed", "success");
      setTransfer((t) => ({ ...t, amount: "" }));
      loadAccounts();
    } catch (err) {
      addToast(err.response?.data?.detail || "Transfer failed", "error");
    }
  };

  const handleReconcile = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/accounts/${reconcileTarget.id}/reconcile`, { actual_balance: actualBalance });
      addToast("Account balance reconciled", "success");
      setReconcileTarget(null);
      loadAccounts();
    } catch (err) {
      addToast(err.response?.data?.detail || "Reconciliation failed", "error");
    }
  };

  const toggleArchive = async (acc) => {
    try {
      await api.patch(`/accounts/${acc.id}`, { is_archived: !acc.is_archived });
      addToast(acc.is_archived ? "Account restored" : "Account archived", "info");
      loadAccounts();
    } catch (err) {
      addToast(err.response?.data?.detail || "Action failed", "error");
    }
  };

  const downloadStatement = async (acc) => {
    try {
      const res = await api.get(`/accounts/${acc.id}/statement`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${acc.name.replace(/\s+/g, "_")}_statement.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      addToast("Failed to export statement", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Accounts"
        subtitle="Manage bank accounts, wallets, credit cards, atomic transfers, and reconciliation"
        actions={
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
              className="rounded border-slate-300"
            />
            Show archived accounts
          </label>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadAccounts} />}

      {loading ? (
        <SkeletonCards count={3} />
      ) : accounts.length === 0 ? (
        <EmptyState
          icon={Wallet}
          title="No accounts added yet"
          description="Create your first bank account, cash wallet, or credit card below to start tracking."
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {accounts.map((acc) => (
            <div
              key={acc.id}
              className={`bg-white dark:bg-slate-900 border rounded-xl p-5 shadow-sm ${
                acc.is_archived ? "opacity-65 border-dashed border-slate-300 dark:border-slate-700" : "border-slate-200 dark:border-slate-800"
              }`}
            >
              <div className="flex items-start justify-between">
                <div>
                  <span className="text-[11px] uppercase tracking-wider font-semibold text-teal-600 dark:text-teal-400">
                    {acc.account_type.replace("_", " ")}
                  </span>
                  <h3 className="text-base font-bold text-slate-900 dark:text-white mt-0.5">{acc.name}</h3>
                  {acc.institution && <p className="text-xs text-slate-500">{acc.institution}</p>}
                </div>
                <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-xs font-semibold">{acc.currency}</span>
              </div>

              <div className="mt-4">
                <p className="text-xs text-slate-500">Current Ledger Balance</p>
                <p className="text-2xl font-bold tabular-nums text-slate-900 dark:text-white">
                  {formatCurrency(acc.current_balance, acc.currency)}
                </p>
                {acc.last_reconciled_at && (
                  <p className="text-[11px] text-emerald-600 dark:text-emerald-400 mt-1 flex items-center gap-1">
                    <CheckCircle className="w-3 h-3" /> Reconciled {formatShortDate(acc.last_reconciled_at)}
                  </p>
                )}
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap gap-2">
                <button
                  onClick={() => downloadStatement(acc)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
                >
                  <Download className="w-3.5 h-3.5" /> Statement
                </button>
                {!isDemo && (
                  <>
                    <button
                      onClick={() => {
                        setReconcileTarget(acc);
                        setActualBalance(String(acc.current_balance));
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
                    >
                      <Scale className="w-3.5 h-3.5" /> Reconcile
                    </button>
                    <button
                      onClick={() => toggleArchive(acc)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
                    >
                      <Archive className="w-3.5 h-3.5" /> {acc.is_archived ? "Restore" : "Archive"}
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {!isDemo && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Create Account */}
          <form
            onSubmit={handleCreateAccount}
            className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <Plus className="w-4 h-4 text-emerald-600" /> Add Financial Account
            </h2>
            <div className="grid sm:grid-cols-2 gap-3">
              <input
                type="text"
                required
                placeholder="Account Name (e.g. SBI Savings)"
                value={newAcc.name}
                onChange={(e) => setNewAcc({ ...newAcc, name: e.target.value })}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <select
                value={newAcc.account_type}
                onChange={(e) => setNewAcc({ ...newAcc, account_type: e.target.value })}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="bank">Bank Account</option>
                <option value="savings">Savings Account</option>
                <option value="digital_wallet">Digital Wallet / UPI</option>
                <option value="credit_card">Credit Card</option>
                <option value="cash">Cash Wallet</option>
              </select>
              <input
                type="text"
                placeholder="Institution (Optional)"
                value={newAcc.institution}
                onChange={(e) => setNewAcc({ ...newAcc, institution: e.target.value })}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <div className="flex gap-2">
                <select
                  value={newAcc.currency}
                  onChange={(e) => setNewAcc({ ...newAcc, currency: e.target.value })}
                  className="px-2.5 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                >
                  <option value="INR">INR</option>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                </select>
                <input
                  type="number"
                  step="0.01"
                  required
                  placeholder="Opening Balance"
                  value={newAcc.opening_balance}
                  onChange={(e) => setNewAcc({ ...newAcc, opening_balance: e.target.value })}
                  className="flex-1 px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                />
              </div>
            </div>
            <button className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-sm font-medium hover:opacity-90">
              Create Account
            </button>
          </form>

          {/* Atomic Transfer */}
          <form
            onSubmit={handleTransfer}
            className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-3"
          >
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <ArrowLeftRight className="w-4 h-4 text-teal-600" /> Atomic Account Transfer
            </h2>
            <p className="text-xs text-slate-500">
              Internal transfers never inflate income or expenses and execute inside a single ACID transaction.
            </p>
            <div className="grid sm:grid-cols-2 gap-3">
              <select
                value={transfer.from_account_id}
                onChange={(e) => setTransfer({ ...transfer, from_account_id: e.target.value })}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                required
              >
                <option value="">From Account</option>
                {accounts.filter((a) => !a.is_archived).map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.currency})
                  </option>
                ))}
              </select>
              <select
                value={transfer.to_account_id}
                onChange={(e) => setTransfer({ ...transfer, to_account_id: e.target.value })}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                required
              >
                <option value="">To Account</option>
                {accounts.filter((a) => !a.is_archived).map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.currency})
                  </option>
                ))}
              </select>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                placeholder="Amount"
                value={transfer.amount}
                onChange={(e) => setTransfer({ ...transfer, amount: e.target.value })}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
              <input
                type="text"
                required
                placeholder="Description"
                value={transfer.description}
                onChange={(e) => setTransfer({ ...transfer, description: e.target.value })}
                className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
            <button className="px-4 py-2 rounded-lg bg-teal-600 text-white text-sm font-medium hover:bg-teal-700">
              Transfer Funds
            </button>
          </form>
        </div>
      )}

      {reconcileTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <form
            onSubmit={handleReconcile}
            className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl max-w-md w-full p-5 space-y-4 shadow-xl"
          >
            <h3 className="text-base font-semibold text-slate-900 dark:text-white">
              Reconcile: {reconcileTarget.name}
            </h3>
            <p className="text-xs text-slate-500">
              Enter your verified bank/wallet balance. Any discrepancy creates an audited adjustment entry.
            </p>
            <input
              type="number"
              step="0.01"
              required
              value={actualBalance}
              onChange={(e) => setActualBalance(e.target.value)}
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReconcileTarget(null)}
                className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-sm"
              >
                Cancel
              </button>
              <button className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-sm font-medium">
                Save Reconciliation
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
