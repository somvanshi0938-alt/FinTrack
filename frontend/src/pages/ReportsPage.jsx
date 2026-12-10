import { useState } from "react";
import { Download, FileText } from "lucide-react";
import { PageHeader } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import api from "../services/api";
import { getMonthBounds } from "../utils/formatters";

export default function ReportsPage() {
  const { user } = useAuth();
  const { addToast } = useToast();
  const bounds = getMonthBounds();

  const [reportType, setReportType] = useState("monthly");
  const [currency, setCurrency] = useState(user?.default_currency || "INR");
  const [startDate, setStartDate] = useState(bounds.start);
  const [endDate, setEndDate] = useState(bounds.end);
  const [downloading, setDownloading] = useState(false);

  const downloadPdf = async () => {
    setDownloading(true);
    try {
      const res = await api.get("/reports/pdf", {
        params: {
          report_type: reportType,
          currency,
          start_date: startDate || undefined,
          end_date: endDate || undefined,
        },
        responseType: "blob",
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `fintrackk_${reportType}_report.pdf`;
      a.click();
      URL.revokeObjectURL(url);
      addToast("PDF report downloaded", "success");
    } catch {
      addToast("Failed to generate PDF report", "error");
    } finally {
      setDownloading(false);
    }
  };

  const downloadCsv = async () => {
    try {
      const res = await api.get("/transactions/export", {
        params: { start_date: startDate || undefined, end_date: endDate || undefined },
        responseType: "blob",
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "fintrackk_transactions_export.csv";
      a.click();
      URL.revokeObjectURL(url);
      addToast("CSV export downloaded", "success");
    } catch {
      addToast("CSV export failed", "error");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Reports & Exports"
        subtitle="Generate branded PDF financial reports with embedded charts or download formula-safe CSV exports"
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm space-y-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-lg bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">Branded PDF Report</h2>
              <p className="text-xs text-slate-500">
                Includes executive KPIs, category & cash flow charts, budget performance, and ledger summary.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Report Period</label>
              <select
                value={reportType}
                onChange={(e) => setReportType(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="monthly">Monthly Report</option>
                <option value="annual">Annual Report</option>
                <option value="custom">Custom Range</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Currency</label>
              <select
                value={currency}
                onChange={(e) => setCurrency(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              >
                <option value="INR">INR</option>
                <option value="USD">USD</option>
                <option value="EUR">EUR</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Start Date</label>
              <input
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">End Date</label>
              <input
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800"
              />
            </div>
          </div>

          <button
            onClick={downloadPdf}
            disabled={downloading}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg bg-slate-900 dark:bg-emerald-600 text-white text-sm font-semibold hover:opacity-90 disabled:opacity-60"
          >
            <Download className="w-4 h-4" />
            {downloading ? "Generating PDF..." : "Download PDF Report"}
          </button>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 shadow-sm space-y-4">
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">Spreadsheet CSV Export</h2>
          <p className="text-sm text-slate-500">
            Export filtered transactions with automatic formula-injection sanitization for Excel and Google Sheets.
          </p>
          <button
            onClick={downloadCsv}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg border border-slate-300 dark:border-slate-700 text-sm font-medium hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <Download className="w-4 h-4" /> Export Transactions CSV
          </button>
        </div>
      </div>
    </div>
  );
}
