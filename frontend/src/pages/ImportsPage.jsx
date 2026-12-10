import { useCallback, useEffect, useState } from "react";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
import { EmptyState, ErrorBanner, PageHeader, SkeletonCards } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { formatShortDate } from "../utils/formatters";

export default function ImportsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const isDemo = user?.role === "demo";

  const [accounts, setAccounts] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [file, setFile] = useState(null);
  const [accountId, setAccountId] = useState("");
  const [preview, setPreview] = useState(null);
  const [mapping, setMapping] = useState({
    date: "Date",
    description: "Narration",
    merchant: "Merchant",
    debit: "Debit",
    credit: "Credit",
    payment_method: "PaymentMethod",
  });
  const [importing, setImporting] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [aRes, jRes] = await Promise.all([api.get("/accounts"), api.get("/imports")]);
      setAccounts(aRes.data);
      setJobs(jRes.data);
      if (aRes.data.length) setAccountId((prev) => prev || aRes.data[0].id);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load import history.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleFileSelect = async (selectedFile) => {
    setFile(selectedFile);
    setPreview(null);
    if (!selectedFile) return;
    const fd = new FormData();
    fd.append("file", selectedFile);
    try {
      const res = await api.post("/imports/preview", fd);
      setPreview(res.data);
      const headers = res.data.headers || [];
      setMapping((prev) => ({
        date: headers.find((h) => /date/i.test(h)) || prev.date,
        description: headers.find((h) => /desc|narr|remark|particular/i.test(h)) || prev.description,
        merchant: headers.find((h) => /merch|payee/i.test(h)) || prev.merchant,
        debit: headers.find((h) => /debit|withdraw/i.test(h)) || prev.debit,
        credit: headers.find((h) => /credit|deposit/i.test(h)) || prev.credit,
        payment_method: headers.find((h) => /method|mode/i.test(h)) || prev.payment_method,
      }));
    } catch (err) {
      addToast(err.response?.data?.detail || "Unable to preview CSV", "error");
    }
  };

  const handleImport = async (e) => {
    e.preventDefault();
    if (!file || !accountId) return;
    setImporting(true);
    try {
      const fd = new FormData();
      fd.append("account_id", accountId);
      fd.append("column_mapping", JSON.stringify(mapping));
      fd.append("file", file);
      const res = await api.post("/imports", fd);
      addToast(
        `Imported ${res.data.imported_rows} rows (${res.data.duplicate_rows} duplicates, ${res.data.failed_rows} failed)`,
        "success"
      );
      setFile(null);
      setPreview(null);
      loadData();
    } catch (err) {
      addToast(err.response?.data?.detail || "Import failed", "error");
    } finally {
      setImporting(false);
    }
  };

  const downloadErrors = async (jobId) => {
    try {
      const res = await api.get(`/imports/${jobId}/errors`, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `import_errors_${jobId.slice(0, 8)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      addToast("Could not download error report", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Bank Statement CSV Import"
        subtitle="Upload bank CSV statements with flexible column mapping, checksum deduplication, and ML categorization"
      />

      {error && <ErrorBanner message={error} onRetry={loadData} />}

      {!isDemo && (
        <form
          onSubmit={handleImport}
          className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4"
        >
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">
                Destination Account
              </label>
              <select
                required
                value={accountId}
                onChange={(e) => setAccountId(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="">Select Account</option>
                {accounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.currency})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-600 dark:text-slate-300 mb-1">
                CSV Statement File (Max 5 MB)
              </label>
              <input
                type="file"
                accept=".csv"
                onChange={(e) => handleFileSelect(e.target.files?.[0] || null)}
                className="w-full text-xs file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:bg-slate-900 file:text-white"
              />
            </div>
          </div>

          {preview && (
            <div className="space-y-4 pt-3 border-t border-slate-100 dark:border-slate-800">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Column Mapping</h3>
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
                {Object.keys(mapping).map((field) => (
                  <div key={field}>
                    <label className="block text-[11px] text-slate-500 mb-1 capitalize">
                      {field.replace("_", " ")}
                    </label>
                    <select
                      value={mapping[field]}
                      onChange={(e) => setMapping({ ...mapping, [field]: e.target.value })}
                      className="w-full px-2 py-1.5 text-xs rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
                    >
                      <option value="">(None)</option>
                      {preview.headers.map((h) => (
                        <option key={h} value={h}>
                          {h}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>

              <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 dark:bg-slate-800">
                    <tr>
                      {preview.headers.map((h) => (
                        <th key={h} className="p-2 text-left font-medium text-slate-500">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {preview.preview_rows.slice(0, 5).map((row, i) => (
                      <tr key={i}>
                        {preview.headers.map((h) => (
                          <td key={h} className="p-2 truncate max-w-[160px]">
                            {row[h]}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <button
                type="submit"
                disabled={importing}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-60"
              >
                <Upload className="w-4 h-4" />
                {importing ? "Importing & Categorizing..." : "Start CSV Import"}
              </button>
            </div>
          )}
        </form>
      )}

      {loading ? (
        <SkeletonCards count={2} />
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={FileSpreadsheet}
          title="No CSV import history yet"
          description="Upload a synthetic Indian bank statement CSV above to preview and import transactions."
        />
      ) : (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl shadow-sm overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 dark:bg-slate-800/70 text-xs text-slate-500 uppercase">
              <tr>
                <th className="p-3 text-left">File</th>
                <th className="p-3 text-left">Date</th>
                <th className="p-3 text-right">Total</th>
                <th className="p-3 text-right">Imported</th>
                <th className="p-3 text-right">Duplicates</th>
                <th className="p-3 text-right">Failed</th>
                <th className="p-3 text-right">Error Report</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="p-3 font-medium">{j.filename}</td>
                  <td className="p-3 text-xs text-slate-500">{formatShortDate(j.created_at)}</td>
                  <td className="p-3 text-right">{j.total_rows}</td>
                  <td className="p-3 text-right text-emerald-600 font-semibold">{j.imported_rows}</td>
                  <td className="p-3 text-right text-amber-600">{j.duplicate_rows}</td>
                  <td className="p-3 text-right text-rose-600">{j.failed_rows}</td>
                  <td className="p-3 text-right">
                    {(j.failed_rows > 0 || j.duplicate_rows > 0) && (
                      <button
                        onClick={() => downloadErrors(j.id)}
                        className="inline-flex items-center gap-1 text-xs font-medium text-teal-600 hover:underline"
                      >
                        <Download className="w-3.5 h-3.5" /> CSV
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
