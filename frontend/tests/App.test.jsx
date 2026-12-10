import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AuthPage from "../src/pages/AuthPage";
import BudgetsPage from "../src/pages/BudgetsPage";
import DashboardPage from "../src/pages/DashboardPage";
import TransactionsPage from "../src/pages/TransactionsPage";
import { ToastProvider } from "../src/context/ToastContext";
import api from "../src/services/api";

vi.mock("../src/services/api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock("../src/context/AuthContext", () => ({
  useAuth: () => ({
    user: { id: "u1", full_name: "Ritesh Singh", email: "ritesh@fintrackk.dev", role: "standard", default_currency: "INR" },
    preferences: { theme: "light" },
    loading: false,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    toggleTheme: vi.fn(),
    refreshUser: vi.fn(),
    setPreferences: vi.fn(),
  }),
}));

describe("FinTrackK Frontend Suite (JavaScript/JSX)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders AuthPage and switches between Sign In and Create Account", () => {
    render(
      <MemoryRouter>
        <ToastProvider>
          <AuthPage />
        </ToastProvider>
      </MemoryRouter>
    );
    expect(screen.getByText(/Clarity over every rupee/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Create Account/i }));
    expect(screen.getByPlaceholderText("Ritesh Singh")).toBeInTheDocument();
  });

  it("renders DashboardPage KPIs and charts from API response", async () => {
    api.get.mockResolvedValueOnce({
      data: {
        currency: "INR",
        kpis: {
          total_balance: 54000,
          monthly_income: 78000,
          monthly_expenses: 24000,
          net_cash_flow: 54000,
          savings_rate_percent: 69.2,
          budget_utilization_percent: 48.0,
          expense_growth_percent: -5.2,
        },
        charts: {
          monthly_trends: [{ month: "2026-11", income: 78000, expenses: 24000, cumulative_savings: 54000 }],
          category_breakdown: [{ category: "Rent", color: "#8B5CF6", amount: 18500, percentage: 77 }],
          daily_heatmap: [{ date: "2026-11-02", amount: 18500 }],
          budget_vs_actual: [{ name: "Food", budget: 8000, actual: 3200 }],
        },
        upcoming_recurring: [],
        recent_transactions: [],
      },
    });

    render(
      <MemoryRouter>
        <ToastProvider>
          <DashboardPage />
        </ToastProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Financial Overview")).toBeInTheDocument());
    expect(screen.getAllByText(/₹54,000\.00/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Monthly Income vs Expenses")).toBeInTheDocument();
  });

  it("renders TransactionsPage and displays error recovery banner on failure", async () => {
    api.get.mockImplementation((url) => {
      if (url === "/accounts") return Promise.resolve({ data: [] });
      if (url === "/transactions/categories") return Promise.resolve({ data: [] });
      return Promise.reject({ response: { data: { detail: "Backend unavailable" } } });
    });

    render(
      <MemoryRouter>
        <ToastProvider>
          <TransactionsPage />
        </ToastProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Backend unavailable")).toBeInTheDocument());
    expect(screen.getByRole("button", { name: /Retry/i })).toBeInTheDocument();
  });

  it("renders BudgetsPage utilization bar", async () => {
    api.get.mockImplementation((url) => {
      if (url === "/budgets") {
        return Promise.resolve({
          data: [
            {
              id: "b1",
              name: "Food & Dining",
              category_name: "Food and Dining",
              period_type: "monthly",
              limit_amount: "8000.00",
              effective_limit: "8000.00",
              spent_amount: "4000.00",
              remaining_amount: "4000.00",
              utilization_percent: "50.00",
              currency: "INR",
              triggered_thresholds: [50],
            },
          ],
        });
      }
      return Promise.resolve({ data: [] });
    });

    render(
      <MemoryRouter>
        <ToastProvider>
          <BudgetsPage />
        </ToastProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("50.0% utilized")).toBeInTheDocument());
    expect(screen.getByText("50% Alert Triggered")).toBeInTheDocument();
  });
});
