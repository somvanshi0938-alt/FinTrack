import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Download, Plus, Sparkles, Tag, Trash2, ArrowLeftRight } from "lucide-react";
import { ConfirmDialog, EmptyState, ErrorBanner, PageHeader, SkeletonCards } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatCurrency, formatShortDate } from "../utils/formatters";

export default function TransactionsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";
  const [searchParams] = useSearchParams();

  const [txData, setTxData] = useState({ items: [], total: 0, page: 1, total_pages: 1 });
  const [accounts, setAccounts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [filters, setFilters] = useState({
    search: searchParams.get("search") || "",
    account_id: "",
    category_id: "",
    transaction_type: "",
    start_date: "",
    end_date: "",
    page: 1,
  });

  const [selectedIds, setSelectedIds] = useState([]);
  const [bulkCatId, setBulkCatId] = useState("");
  const [deleteTarget, setDeleteTarget] = useState(null);

  const [showAdd, setShowAdd] = useState(false);
  const [newTx, setNewTx] = useState({
    account_id: "",
    category_id: "",
    amount: "",
    transaction_type: "expense",
    merchant: "",
    description: "",
    transaction_date: new Date().toISOString().slice(0, 16),
    payment_method: "upi",
    tags: "",
    auto_categorize: true,
  });
  const [mlPreview, setMlPreview] = useState(null);
  const [customCat, setCustomCat] = useState({ name: "", kind: "expense" });

  const loadMetadata = useCallback(async () => {
    try {
      const [accRes, catRes] = await Promise.all([api.get("/accounts"), api.get("/transactions/categories")]);
      setAccounts(accRes.data);
      setCategories(catRes.data);
      if (accRes.data.length > 0) {
        setNewTx((prev) => ({ ...prev, account_id: prev.account_id || accRes.data[0].id }));
      }
    } catch {
      // handled in main load
    }
  }, []);

  const loadTransactions = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = { page: filters.page, page_size: 15 };
      Object.entries(filters).forEach(([k, v]) => {
        if (v !== "" && k !== "page") params[k] = v;
      });
      const res = await api.get("/transactions", { params });
      setTxData(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load transactions.");
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    loadMetadata();
  }, [loadMetadata]);

  useEffect(() => {
    loadTransactions();
  }, [loadTransactions]);

  const previewMLCategory = async () => {
    if (!newTx.description.trim()) return;
    try {
      const res = await api.post("/transactions/categorize-preview", {
        description: newTx.description,
        merchant: newTx.merchant || null,
      });
      setMlPreview(res.data);
    } catch {
      addToast("Preview unavailable", "error");
    }
  };

  const handleAddTx = async (e) => {
    e.preventDefault();
    try {
      await api.post("/transactions", {
        ...newTx,
        category_id: newTx.category_id || null,
        transaction_date: new Date(newTx.transaction_date).toISOString(),
        tags: newTx.tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      });
      addToast("Transaction recorded", "success");
      setShowAdd(false);
      setMlPreview(null);
      setNewTx((t) => ({ ...t, amount: "", merchant: "", description: "", tags: "" }));
      loadTransactions();
    } catch (err) {
      addToast(err.response?.data?.detail || "Failed to add transaction", "error");
    }
  };

  const handleCreateCustomCat = async (e) => {
    e.preventDefault();
    if (!customCat.name.trim()) return;
    try {
      await api.post("/transactions/categories", customCat);
      addToast("Custom category added", "success");
      setCustomCat({ name: "", kind: "expense" });
      loadMetadata();
    } catch (err) {
      addToast(err.response?.data?.detail || "Could not create category", "error");
    }
  };

  const handleBulkCategorize = async () => {
    if (!selectedIds.length || !bulkCatId) return;
    try {
      await api.patch("/transactions/bulk-categorize", { transaction_ids: selectedIds, category_id: bulkCatId });
      addToast(`Updated ${selectedIds.length} transactions`, "success");
      setSelectedIds([]);
      loadTransactions();
    } catch (err) {
      addToast(err.response?.data?.detail || "Bulk update failed", "error");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/transactions/${deleteTarget.id}`);
      addToast("Transaction deleted and balance recomputed", "info");
      setDeleteTarget(null);
      loadTransactions();
    } catch (err) {
      addToast(err.response?.data?.detail || "Delete failed", "error");
    }
  };

  const exportCsv = async () => {
    try {
      const res = await api.get("/transactions/export", {
        params: {
          search: filters.search || undefined,
          account_id: filters.account_id || undefined,
          category_id: filters.category_id || undefined,
          transaction_type: filters.transaction_type || undefined,
          start_date: filters.start_date || undefined,
          end_date: filters.end_date || undefined,
        },
        responseType: "blob",
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "fintrackk_transactions.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      addToast("CSV export failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Transaction Ledger"
        subtitle="Filter, search, auto-categorize with Scikit-learn, and export ledger history"
        actions={
          <>
            <button
              onClick={exportCsv}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Download className="w-4 h-4" /> Export CSV
            </button>
            {!isDemo && (
              <button
                onClick={() => setShowAdd((s) => !s)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-xs font-semibold hover:opacity-90"
              >
                <Plus className="w-4 h-4" /> Add Transaction
              </button>
            )}
          </>
        }
      />

      {showAdd && !isDemo && (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">New Transaction Entry</h2>
          <form onSubmit={handleAddTx} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <select
              required
              value={newTx.account_id}
              onChange={(e) => setNewTx({ ...newTx, account_id: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="">Select Account</option>
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.currency})
                </option>
              ))}
            </select>
            <select
              value={newTx.transaction_type}
              onChange={(e) => setNewTx({ ...newTx, transaction_type: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="expense">Expense</option>
              <option value="income">Income</option>
            </select>
            <input
              type="number"
              step="0.01"
              min="0.01"
              required
              placeholder="Amount"
              value={newTx.amount}
              onChange={(e) => setNewTx({ ...newTx, amount: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="datetime-local"
              required
              value={newTx.transaction_date}
              onChange={(e) => setNewTx({ ...newTx, transaction_date: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="text"
              placeholder="Merchant (e.g. Swiggy)"
              value={newTx.merchant}
              onChange={(e) => setNewTx({ ...newTx, merchant: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <input
              type="text"
              required
              placeholder="Description"
              value={newTx.description}
              onChange={(e) => setNewTx({ ...newTx, description: e.target.value })}
              className="sm:col-span-2 px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={newTx.category_id}
              onChange={(e) => setNewTx({ ...newTx, category_id: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="">Auto-categorize with ML</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Tags (comma-separated)"
              value={newTx.tags}
              onChange={(e) => setNewTx({ ...newTx, tags: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <select
              value={newTx.payment_method}
              onChange={(e) => setNewTx({ ...newTx, payment_method: e.target.value })}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            >
              <option value="upi">UPI</option>
              <option value="credit_card">Credit Card</option>
              <option value="debit_card">Debit Card</option>
              <option value="bank_transfer">Bank Transfer</option>
              <option value="cash">Cash</option>
            </select>
            <div className="sm:col-span-2 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={previewMLCategory}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-teal-500 text-teal-700 dark:text-teal-300 text-xs font-medium hover:bg-teal-50 dark:hover:bg-teal-950/50"
              >
                <Sparkles className="w-3.5 h-3.5" /> Predict Category
              </button>
              <button
                type="submit"
                className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700"
              >
                Save Entry
              </button>
            </div>
          </form>

          {mlPreview && (
            <div className="p-3 rounded-lg bg-teal-50 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-800 text-xs flex flex-wrap items-center justify-between gap-2">
              <span>
                Predicted: <strong>{mlPreview.predicted_category}</strong> ({Math.round(mlPreview.confidence * 100)}%
                confidence via {mlPreview.source})
              </span>
              {mlPreview.needs_manual_review && (
                <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-800">Low confidence — review recommended</span>
              )}
            </div>
          )}

          {/* Quick Custom Category */}
          <form onSubmit={handleCreateCustomCat} className="pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-2">
            <Tag className="w-3.5 h-3.5 text-slate-400" />
            <input
              type="text"
              placeholder="New custom category..."
              value={customCat.name}
              onChange={(e) => setCustomCat({ ...customCat, name: e.target.value })}
              className="px-2.5 py-1 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
            />
            <button className="px-2.5 py-1 rounded-lg bg-slate-200 dark:bg-slate-700 text-xs font-medium">Add Category</button>
          </form>
        </div>
      )}

      {/* Filter Bar */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <input
          type="text"
          placeholder="Search description / merchant..."
          value={filters.search}
          onChange={(e) => setFilters({ ...filters, search: e.target.value, page: 1 })}
          className="px-3 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        />
        <select
          value={filters.account_id}
          onChange={(e) => setFilters({ ...filters, account_id: e.target.value, page: 1 })}
          className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        >
          <option value="">All Accounts</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <select
          value={filters.category_id}
          onChange={(e) => setFilters({ ...filters, category_id: e.target.value, page: 1 })}
          className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          value={filters.transaction_type}
          onChange={(e) => setFilters({ ...filters, transaction_type: e.target.value, page: 1 })}
          className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        >
          <option value="">All Types</option>
          <option value="expense">Expense</option>
          <option value="income">Income</option>
          <option value="transfer_in">Transfer In</option>
          <option value="transfer_out">Transfer Out</option>
        </select>
        <input
          type="date"
          value={filters.start_date}
          onChange={(e) => setFilters({ ...filters, start_date: e.target.value, page: 1 })}
          className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        />
        <input
          type="date"
          value={filters.end_date}
          onChange={(e) => setFilters({ ...filters, end_date: e.target.value, page: 1 })}
          className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800"
        />
      </div>

      {/* Bulk Categorize Toolbar */}
      {selectedIds.length > 0 && !isDemo && (
        <div className="bg-slate-900 text-white rounded-xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs">
          <span>{selectedIds.length} transaction(s) selected</span>
          <div className="flex items-center gap-2">
            <select
              value={bulkCatId}
              onChange={(e) => setBulkCatId(e.target.value)}
              className="px-2.5 py-1 rounded bg-slate-800 border border-slate-700"
            >
              <option value="">Assign category...</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <button onClick={handleBulkCategorize} className="px-3 py-1 rounded bg-emerald-600 font-semibold">
              Apply
            </button>
          </div>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={loadTransactions} />}

      {loading ? (
        <SkeletonCards count={2} />
      ) : txData.items.length === 0 ? (
        <EmptyState
          icon={ArrowLeftRight}
          title="No transactions match these filters"
          description="Try clearing search filters or add a new transaction entry."
        />
      ) : (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs text-slate-500 uppercase">
                <tr>
                  {!isDemo && <th className="p-3 w-8" />}
                  <th className="p-3 text-left">Date</th>
                  <th className="p-3 text-left">Account</th>
                  <th className="p-3 text-left">Description</th>
                  <th className="p-3 text-left">Category</th>
                  <th className="p-3 text-right">Amount</th>
                  {!isDemo && <th className="p-3 text-right">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {txData.items.map((tx) => {
                  const isCredit = tx.transaction_type === "income" || tx.transaction_type === "transfer_in";
                  const checked = selectedIds.includes(tx.id);
                  return (
                    <tr key={tx.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      {!isDemo && (
                        <td className="p-3">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) =>
                              setSelectedIds((prev) =>
                                e.target.checked ? [...prev, tx.id] : prev.filter((i) => i !== tx.id)
                              )
                            }
                          />
                        </td>
                      )}
                      <td className="p-3 text-xs text-slate-500 whitespace-nowrap">{formatShortDate(tx.transaction_date)}</td>
                      <td className="p-3 text-xs font-medium text-slate-700 dark:text-slate-300">{tx.account_name}</td>
                      <td className="p-3">
                        <p className="font-medium text-slate-900 dark:text-white text-xs sm:text-sm">{tx.description}</p>
                        <div className="flex flex-wrap gap-1.5 mt-0.5 text-[11px] text-slate-400">
                          {tx.merchant && <span>{tx.merchant}</span>}
                          <span>• {tx.payment_method}</span>
                          {tx.prediction_confidence != null && (
                            <span className="text-teal-600 dark:text-teal-400">
                              • ML {Math.round(tx.prediction_confidence * 100)}%
                            </span>
                          )}
                          {tx.needs_manual_review && (
                            <span className="px-1.5 py-0.2 rounded bg-amber-100 text-amber-800">Review</span>
                          )}
                        </div>
                      </td>
                      <td className="p-3">
                        <span className="px-2 py-0.5 rounded-full text-xs bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                          {tx.category_name || tx.transaction_type.replace("_", " ")}
                        </span>
                      </td>
                      <td
                        className={`p-3 text-right font-semibold tabular-nums whitespace-nowrap ${
                          isCredit ? "text-emerald-600 dark:text-emerald-400" : "text-slate-900 dark:text-slate-100"
                        }`}
                      >
                        {isCredit ? "+" : "-"}
                        {formatCurrency(tx.amount, tx.currency)}
                      </td>
                      {!isDemo && (
                        <td className="p-3 text-right">
                          <button
                            onClick={() => setDeleteTarget(tx)}
                            className="p-1.5 rounded text-slate-400 hover:text-rose-600"
                            title="Delete transaction"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="px-4 py-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
            <span>
              Showing page {txData.page} of {txData.total_pages} ({txData.total} records)
            </span>
            <div className="flex gap-2">
              <button
                disabled={filters.page <= 1}
                onClick={() => setFilters((f) => ({ ...f, page: f.page - 1 }))}
                className="px-3 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={filters.page >= txData.total_pages}
                onClick={() => setFilters((f) => ({ ...f, page: f.page + 1 }))}
                className="px-3 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Transaction?"
        message="This will remove the transaction and recompute the account ledger balance."
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
