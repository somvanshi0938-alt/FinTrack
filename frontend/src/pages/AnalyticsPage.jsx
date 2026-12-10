import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, Lightbulb } from "lucide-react";
import { EmptyState, ErrorBanner, PageHeader, SkeletonCards, StatCard } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import api from "../services/api";
import { formatCurrency, formatPercent } from "../utils/formatters";

export default function AnalyticsPage() {
  const { user } = useAuth();
  const [currency, setCurrency] = useState(user?.default_currency || "INR");
  const [data, setData] = useState(null);
  const [insights, setInsights] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [aRes, iRes] = await Promise.all([
        api.get("/analytics/expenses", { params: { currency } }),
        api.get("/insights", { params: { currency } }),
      ]);
      setData(aRes.data);
      setInsights(iRes.data.insights || []);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load analytics.");
    } finally {
      setLoading(false);
    }
  }, [currency]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const s = data?.summary || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Analytics & Insights"
        subtitle="Pandas & NumPy spending behavior, merchant distribution, and financial year comparisons"
        actions={
          <select
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            className="px-3 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
          >
            <option value="INR">INR</option>
            <option value="USD">USD</option>
            <option value="EUR">EUR</option>
          </select>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadAnalytics} />}

      {loading ? (
        <SkeletonCards count={4} />
      ) : s.transaction_count === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="No ledger analytics yet"
          description="Record income and expense entries or import a CSV statement to compute analytics."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard label="Total Income" value={formatCurrency(s.total_income, currency)} tone="positive" />
            <StatCard label="Total Expenses" value={formatCurrency(s.total_expenses, currency)} tone="negative" />
            <StatCard
              label="Avg Daily Expense"
              value={formatCurrency(s.avg_daily_expense, currency)}
              subtitle={`${s.transaction_count} transactions`}
            />
            <StatCard label="Savings Rate" value={formatPercent(s.savings_rate_percent)} tone="positive" />
          </div>

          {/* Deterministic Financial Insights */}
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2 mb-3">
              <Lightbulb className="w-4 h-4 text-amber-500" /> Deterministic Financial Insights
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {insights.map((ins) => (
                <div
                  key={ins.id}
                  className="p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/50"
                >
                  <p className="text-sm font-semibold text-slate-900 dark:text-white">{ins.title}</p>
                  <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">{ins.detail}</p>
                  <p className="text-[10px] text-slate-400 mt-1.5">{ins.disclaimer}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Top Merchants by Spend</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.merchant_spending} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis dataKey="merchant" type="category" width={115} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => formatCurrency(v, currency)} />
                    <Bar dataKey="total" name="Spent" fill="#0D9488" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Weekly Expense Trajectory</h2>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.weekly_expenses}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="week" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => formatCurrency(v, currency)} />
                    <Line type="monotone" dataKey="expenses" name="Weekly Spend" stroke="#0F172A" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">
                Financial Year Comparison (Apr–Mar)
              </h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.financial_year_comparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="financial_year" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip formatter={(v) => formatCurrency(v, currency)} />
                    <Legend />
                    <Bar dataKey="income" name="Income" fill="#10B981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="expenses" name="Expenses" fill="#0F172A" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm overflow-x-auto">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Category Breakdown Table</h2>
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <th className="pb-2">Category</th>
                    <th className="pb-2 text-right">Txns</th>
                    <th className="pb-2 text-right">Average</th>
                    <th className="pb-2 text-right">Share</th>
                    <th className="pb-2 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.top_categories.map((c) => (
                    <tr key={c.category}>
                      <td className="py-2 font-medium">{c.category}</td>
                      <td className="py-2 text-right">{c.count}</td>
                      <td className="py-2 text-right tabular-nums">{formatCurrency(c.average, currency)}</td>
                      <td className="py-2 text-right">{c.share_percent}%</td>
                      <td className="py-2 text-right font-semibold tabular-nums">{formatCurrency(c.total, currency)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
