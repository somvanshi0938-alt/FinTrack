import { useCallback, useEffect, useState } from "react";
import { Activity, Info } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState, ErrorBanner, PageHeader, SkeletonCards, StatCard } from "../components/UIPrimitives";
import { useAuth } from "../context/AuthContext";
import api from "../services/api";
import { formatCurrency } from "../utils/formatters";

export default function ForecastPage() {
  const { user } = useAuth();
  const [horizon, setHorizon] = useState(3);
  const [category, setCategory] = useState("ALL");
  const [categories, setCategories] = useState([]);
  const [forecastData, setForecastData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const currency = user?.default_currency || "INR";

  useEffect(() => {
    api
      .get("/transactions/categories")
      .then((res) => setCategories(res.data.filter((c) => c.kind !== "income")))
      .catch(() => {});
  }, []);

  const loadForecast = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/forecasts", {
        params: {
          currency,
          horizon_months: horizon,
          category: category === "ALL" ? undefined : category,
        },
      });
      setForecastData(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to generate forecast.");
    } finally {
      setLoading(false);
    }
  }, [currency, horizon, category]);

  useEffect(() => {
    loadForecast();
  }, [loadForecast]);

  const chartSeries =
    forecastData?.status === "ready"
      ? [
          ...forecastData.history.map((h) => ({
            month: h.month,
            actual: h.actual_expense,
          })),
          ...forecastData.forecast.map((f) => ({
            month: f.month,
            predicted: f.predicted_expense,
            band: [f.lower_bound, f.upper_bound],
          })),
        ]
      : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Expense Forecasting Engine"
        subtitle="Chronological backtesting comparing Naive Baseline, Moving Average, and Exponential Smoothing"
        actions={
          <div className="flex flex-wrap gap-2">
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
            >
              <option value="ALL">All Expenses</option>
              {categories.map((c) => (
                <option key={c.id} value={c.name}>
                  {c.name}
                </option>
              ))}
            </select>
            <select
              value={horizon}
              onChange={(e) => setHorizon(Number(e.target.value))}
              className="px-3 py-1.5 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900"
            >
              <option value={3}>3 Months</option>
              <option value={6}>6 Months</option>
              <option value={12}>12 Months</option>
            </select>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadForecast} />}

      {loading ? (
        <SkeletonCards count={3} />
      ) : forecastData?.status === "insufficient_data" ? (
        <EmptyState
          icon={Activity}
          title="Insufficient Historical Data for Forecasting"
          description={forecastData.message}
        />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <StatCard
              label="Selected Model"
              value={forecastData.selected_model?.replace(/_/g, " ")}
              subtitle={`Backtest points: ${forecastData.evaluation?.backtest_points}`}
              icon={Activity}
            />
            <StatCard
              label="Backtest MAE"
              value={formatCurrency(forecastData.evaluation?.mae, currency)}
              subtitle="Mean Absolute Error"
            />
            <StatCard
              label="Backtest RMSE"
              value={formatCurrency(forecastData.evaluation?.rmse, currency)}
              subtitle="Root Mean Squared Error"
            />
          </div>

          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">
              Historical Expenditure & Projected Forecast Band
            </h2>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 12 }} />
                  <Tooltip formatter={(v) => (Array.isArray(v) ? `${v[0]} - ${v[1]}` : formatCurrency(v, currency))} />
                  <Legend />
                  <Area dataKey="band" name="Uncertainty Range" fill="#14B8A6" stroke="none" fillOpacity={0.2} />
                  <Line type="monotone" dataKey="actual" name="Actual Expense" stroke="#0F172A" strokeWidth={2.5} />
                  <Line
                    type="monotone"
                    dataKey="predicted"
                    name="Forecast Expense"
                    stroke="#10B981"
                    strokeWidth={2.5}
                    strokeDasharray="5 5"
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="mt-3 text-xs text-slate-500 flex items-center gap-1.5">
              <Info className="w-3.5 h-3.5 shrink-0" /> {forecastData.disclaimer}
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm overflow-x-auto">
              <h2 className="text-sm font-semibold mb-3">Chronological Backtest Model Comparison</h2>
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <th className="pb-2">Candidate Model</th>
                    <th className="pb-2 text-right">MAE</th>
                    <th className="pb-2 text-right">RMSE</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {forecastData.model_comparison.map((m) => (
                    <tr key={m.model} className={m.model === forecastData.selected_model ? "font-semibold text-teal-700 dark:text-teal-300" : ""}>
                      <td className="py-2">{m.model}</td>
                      <td className="py-2 text-right tabular-nums">{formatCurrency(m.mae, currency)}</td>
                      <td className="py-2 text-right tabular-nums">{formatCurrency(m.rmse, currency)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm overflow-x-auto">
              <h2 className="text-sm font-semibold mb-3">Projected Monthly Cash Flow</h2>
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <th className="pb-2">Month</th>
                    <th className="pb-2 text-right">Predicted Expense</th>
                    <th className="pb-2 text-right">Range</th>
                    <th className="pb-2 text-right">Proj. Cash Flow</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {forecastData.forecast.map((f) => (
                    <tr key={f.month}>
                      <td className="py-2 font-medium">{f.month}</td>
                      <td className="py-2 text-right tabular-nums">{formatCurrency(f.predicted_expense, currency)}</td>
                      <td className="py-2 text-right tabular-nums text-slate-500">
                        {formatCurrency(f.lower_bound, currency)} – {formatCurrency(f.upper_bound, currency)}
                      </td>
                      <td
                        className={`py-2 text-right tabular-nums font-semibold ${
                          f.projected_cash_flow >= 0 ? "text-emerald-600" : "text-rose-600"
                        }`}
                      >
                        {formatCurrency(f.projected_cash_flow, currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
