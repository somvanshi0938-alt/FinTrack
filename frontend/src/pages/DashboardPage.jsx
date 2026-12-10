import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowDownLeft,
  ArrowUpRight,
  CalendarClock,
  PiggyBank,
  TrendingDown,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { EmptyState, ErrorBanner, PageHeader, SkeletonCards, StatCard } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import api from "../services/api";
import { formatCurrency, formatPercent, formatShortDate, getMonthBounds } from "../utils/formatters";

export default function DashboardPage() {
  const { user } = useAuth();
  const bounds = getMonthBounds();
  const [startDate, setStartDate] = useState(bounds.start);
  const [endDate, setEndDate] = useState(bounds.end);
  const [currency, setCurrency] = useState(user?.default_currency || "INR");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const fetchOverview = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/dashboard", {
        params: { currency, start_date: startDate, end_date: endDate },
      });
      setData(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Unable to load financial dashboard.");
    } finally {
      setLoading(false);
    }
  }, [currency, startDate, endDate]);

  useEffect(() => {
    fetchOverview();
  }, [fetchOverview]);

  const kpis = data?.kpis || {};
  const charts = data?.charts || {};
  const maxHeat = Math.max(1, ...(charts.daily_heatmap || []).map((d) => d.amount));

  return (
    <div>
      <PageHeader
        title="Financial Overview"
        subtitle="Real-time ledger balances, cash flow trends, and budget health"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
              className="px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
              aria-label="Currency selector"
            >
              <option value="INR">INR</option>
              <option value="USD">USD</option>
              <option value="EUR">EUR</option>
            </select>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
              aria-label="Start date"
            />
            <span className="text-xs text-slate-400">to</span>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="px-2.5 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
              aria-label="End date"
            />
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={fetchOverview} />}

      {loading ? (
        <SkeletonCards count={4} />
      ) : (
        <div className="space-y-6">
          {/* KPI Row */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard
              label="Total Balance"
              value={formatCurrency(kpis.total_balance, currency)}
              subtitle="Active accounts"
              icon={Wallet}
              tone="neutral"
            />
            <StatCard
              label="Monthly Income"
              value={formatCurrency(kpis.monthly_income, currency)}
              subtitle="Selected period"
              icon={ArrowDownLeft}
              tone="positive"
            />
            <StatCard
              label="Monthly Expenses"
              value={formatCurrency(kpis.monthly_expenses, currency)}
              trend={kpis.expense_growth_percent}
              subtitle="vs prior period"
              icon={ArrowUpRight}
              tone="negative"
            />
            <StatCard
              label="Net Cash Flow"
              value={formatCurrency(kpis.net_cash_flow, currency)}
              subtitle={`Savings Rate: ${formatPercent(kpis.savings_rate_percent)} | Budget: ${formatPercent(
                kpis.budget_utilization_percent
              )}`}
              icon={kpis.net_cash_flow >= 0 ? TrendingUp : TrendingDown}
              tone={kpis.net_cash_flow >= 0 ? "positive" : "negative"}
            />
          </div>

          {/* Primary Charts */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Monthly Income vs Expenses</h2>
                <span className="text-xs text-slate-400">6-Month Trend</span>
              </div>
              {charts.monthly_trends?.length ? (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={charts.monthly_trends}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(v) => formatCurrency(v, currency)} />
                      <Legend />
                      <Bar dataKey="income" name="Income" fill="#10B981" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="expenses" name="Expenses" fill="#0F172A" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={TrendingUp}
                  title="No monthly trend data yet"
                  description="Record income or expense transactions to visualize monthly cash flow."
                />
              )}
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Category Expenditure</h2>
              {charts.category_breakdown?.length ? (
                <>
                  <div className="h-52">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={charts.category_breakdown}
                          dataKey="amount"
                          nameKey="category"
                          innerRadius={45}
                          outerRadius={78}
                          paddingAngle={2}
                        >
                          {charts.category_breakdown.map((entry, idx) => (
                            <Cell key={idx} fill={entry.color || "#0D9488"} />
                          ))}
                        </Pie>
                        <Tooltip formatter={(v) => formatCurrency(v, currency)} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mt-2 space-y-1.5 max-h-28 overflow-y-auto">
                    {charts.category_breakdown.slice(0, 5).map((c) => (
                      <div key={c.category} className="flex items-center justify-between text-xs">
                        <span className="flex items-center gap-2 text-slate-700 dark:text-slate-300">
                          <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: c.color }} />
                          {c.category}
                        </span>
                        <span className="font-medium tabular-nums">
                          {formatCurrency(c.amount, currency)} ({c.percentage}%)
                        </span>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <EmptyState
                  icon={PiggyBank}
                  title="No expenses in range"
                  description="Add expenses or widen the selected date range."
                />
              )}
            </div>
          </div>

          {/* Savings Progression & Budget vs Actual */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">
                Cumulative Savings & Cash Flow Progression
              </h2>
              {charts.monthly_trends?.length ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={charts.monthly_trends}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                      <YAxis tick={{ fontSize: 12 }} />
                      <Tooltip formatter={(v) => formatCurrency(v, currency)} />
                      <Area
                        type="monotone"
                        dataKey="cumulative_savings"
                        name="Cumulative Savings"
                        stroke="#0D9488"
                        fill="#14B8A6"
                        fillOpacity={0.2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-sm text-slate-500">No savings trend available yet.</p>
              )}
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Budget vs Actual Expenditure</h2>
              {charts.budget_vs_actual?.length ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={charts.budget_vs_actual} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <YAxis dataKey="name" type="category" width={110} tick={{ fontSize: 11 }} />
                      <Tooltip formatter={(v) => formatCurrency(v, currency)} />
                      <Legend />
                      <Bar dataKey="budget" name="Budget Limit" fill="#94A3B8" radius={[0, 4, 4, 0]} />
                      <Bar dataKey="actual" name="Actual Spent" fill="#0D9488" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={PiggyBank}
                  title="No active budgets"
                  description="Create category budgets to track real-time utilization."
                  action={
                    <Link to="/budgets" className="text-xs font-semibold text-teal-600 hover:underline">
                      Create a budget →
                    </Link>
                  }
                />
              )}
            </div>
          </div>

          {/* Daily Expense Heatmap + Upcoming Recurring + Recent Transactions */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">Daily Expense Intensity</h2>
              {charts.daily_heatmap?.length ? (
                <div className="grid grid-cols-7 gap-1.5">
                  {charts.daily_heatmap.map((d) => {
                    const ratio = d.amount / maxHeat;
                    const shade =
                      ratio > 0.75
                        ? "bg-emerald-700 text-white"
                        : ratio > 0.45
                        ? "bg-emerald-500 text-white"
                        : ratio > 0.2
                        ? "bg-emerald-300 text-slate-900"
                        : "bg-emerald-100 text-slate-800";
                    return (
                      <div
                        key={d.date}
                        title={`${d.date}: ${formatCurrency(d.amount, currency)}`}
                        className={`p-1.5 rounded text-[10px] font-medium text-center tabular-nums ${shade}`}
                      >
                        {d.date.slice(8)}
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-slate-500">No daily spending entries in selected period.</p>
              )}

              <h3 className="text-sm font-semibold text-slate-900 dark:text-white mt-6 mb-3 flex items-center gap-2">
                <CalendarClock className="w-4 h-4 text-teal-600" /> Upcoming Recurring (14 Days)
              </h3>
              {data?.upcoming_recurring?.length ? (
                <div className="space-y-2">
                  {data.upcoming_recurring.map((r) => (
                    <div
                      key={r.id}
                      className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/70 text-xs"
                    >
                      <div>
                        <p className="font-medium text-slate-900 dark:text-white">{r.name}</p>
                        <p className="text-slate-500">{formatShortDate(r.next_payment_date)}</p>
                      </div>
                      <span className="font-semibold tabular-nums">{formatCurrency(r.amount, r.currency)}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500">No upcoming payments due in the next 14 days.</p>
              )}
            </div>

            <div className="lg:col-span-2 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Recent Transactions</h2>
                <Link to="/transactions" className="text-xs font-medium text-teal-600 hover:underline">
                  View all →
                </Link>
              </div>
              {data?.recent_transactions?.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs text-slate-500 border-b border-slate-200 dark:border-slate-800">
                        <th className="pb-2 font-medium">Date</th>
                        <th className="pb-2 font-medium">Description</th>
                        <th className="pb-2 font-medium">Category</th>
                        <th className="pb-2 font-medium text-right">Amount</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {data.recent_transactions.map((t) => {
                        const isCredit = t.transaction_type === "income" || t.transaction_type === "transfer_in";
                        return (
                          <tr key={t.id}>
                            <td className="py-2.5 text-xs text-slate-500 whitespace-nowrap">
                              {formatShortDate(t.transaction_date)}
                            </td>
                            <td className="py-2.5">
                              <p className="font-medium text-slate-900 dark:text-white text-xs sm:text-sm">
                                {t.description}
                              </p>
                              {t.merchant && <p className="text-[11px] text-slate-400">{t.merchant}</p>}
                            </td>
                            <td className="py-2.5">
                              <span className="px-2 py-0.5 rounded-full text-[11px] bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                                {t.category_name}
                              </span>
                            </td>
                            <td
                              className={`py-2.5 text-right font-semibold tabular-nums text-xs sm:text-sm ${
                                isCredit ? "text-emerald-600 dark:text-emerald-400" : "text-slate-900 dark:text-slate-100"
                              }`}
                            >
                              {isCredit ? "+" : "-"}
                              {formatCurrency(t.amount, t.currency)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  icon={Wallet}
                  title="No transactions recorded"
                  description="Add an account and record your first transaction or import a CSV statement."
                />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
