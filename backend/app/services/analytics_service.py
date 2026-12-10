"""Pandas and NumPy financial analytics engine and deterministic insights service."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.cache import cache
from app.models.finance import Account, Transaction, TransactionCategory
from app.models.planning import Budget, RecurringRule
from app.services.finance_service import calculate_budget_spent, quantize_money


def _load_transactions_df(
    db: Session,
    user_id: str,
    currency: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> pd.DataFrame:
    q = (
        db.query(
            Transaction.id,
            Transaction.amount,
            Transaction.transaction_type,
            Transaction.transaction_date,
            Transaction.merchant,
            Transaction.description,
            Transaction.account_id,
            TransactionCategory.name.label("category_name"),
            TransactionCategory.color.label("category_color"),
        )
        .outerjoin(TransactionCategory, Transaction.category_id == TransactionCategory.id)
        .filter(
            Transaction.user_id == user_id,
            Transaction.currency == currency,
            Transaction.is_reversed.is_(False),
            Transaction.transaction_type.in_(["income", "expense"]),
        )
    )
    if start_date:
        q = q.filter(Transaction.transaction_date >= datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc))
    if end_date:
        q = q.filter(Transaction.transaction_date <= datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc))

    rows = q.order_by(Transaction.transaction_date.asc()).all()
    if not rows:
        return pd.DataFrame(
            columns=["id", "amount", "transaction_type", "transaction_date", "merchant", "description", "account_id", "category_name", "category_color"]
        )
    df = pd.DataFrame(rows, columns=["id", "amount", "transaction_type", "transaction_date", "merchant", "description", "account_id", "category_name", "category_color"])
    df["amount_float"] = df["amount"].astype(float)
    df["tx_dt"] = pd.to_datetime(df["transaction_date"], utc=True)
    df["month"] = df["tx_dt"].dt.strftime("%Y-%m")
    df["day"] = df["tx_dt"].dt.strftime("%Y-%m-%d")
    df["category_name"] = df["category_name"].fillna("Uncategorized")
    df["category_color"] = df["category_color"].fillna("#64748B")
    return df


def get_dashboard_overview(
    db: Session,
    user_id: str,
    currency: str = "INR",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Dict[str, Any]:
    cache_key = f"dash:{user_id}:overview:{currency}:{start_date}:{end_date}"
    cached = cache.get_json(cache_key)
    if cached is not None:
        return cached

    today = datetime.now(timezone.utc).date()
    eff_end = end_date or today
    eff_start = start_date or (eff_end.replace(day=1))
    prev_month_end = eff_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)

    # Account balance strictly for matching currency
    accounts = (
        db.query(Account)
        .filter(Account.user_id == user_id, Account.currency == currency, Account.is_archived.is_(False))
        .all()
    )
    total_balance = quantize_money(sum((Decimal(a.current_balance) for a in accounts), Decimal("0.00")))

    # Load up to 6 months for trends + current/prev comparison
    trend_start = (eff_end.replace(day=1) - timedelta(days=180)).replace(day=1)
    df_all = _load_transactions_df(db, user_id, currency, start_date=min(trend_start, eff_start), end_date=eff_end)

    if df_all.empty:
        monthly_income = Decimal("0.00")
        monthly_expenses = Decimal("0.00")
        prev_expenses = Decimal("0.00")
    else:
        cur_mask = (df_all["tx_dt"].dt.date >= eff_start) & (df_all["tx_dt"].dt.date <= eff_end)
        prev_mask = (df_all["tx_dt"].dt.date >= prev_month_start) & (df_all["tx_dt"].dt.date <= prev_month_end)
        cur_df = df_all[cur_mask]
        prev_df = df_all[prev_mask]

        monthly_income = quantize_money(
            Decimal(str(round(cur_df[cur_df["transaction_type"] == "income"]["amount_float"].sum(), 2)))
        )
        monthly_expenses = quantize_money(
            Decimal(str(round(cur_df[cur_df["transaction_type"] == "expense"]["amount_float"].sum(), 2)))
        )
        prev_expenses = quantize_money(
            Decimal(str(round(prev_df[prev_df["transaction_type"] == "expense"]["amount_float"].sum(), 2)))
        )

    net_cash_flow = quantize_money(monthly_income - monthly_expenses)
    savings_rate = float(round((net_cash_flow / monthly_income) * 100, 2)) if monthly_income > 0 else 0.0
    expense_growth = (
        float(round(((monthly_expenses - prev_expenses) / prev_expenses) * 100, 2))
        if prev_expenses > 0
        else 0.0
    )

    # Budget utilization across active budgets in currency
    budgets = (
        db.query(Budget)
        .filter(Budget.user_id == user_id, Budget.currency == currency, Budget.is_active.is_(True))
        .all()
    )
    budget_vs_actual = []
    total_budget_limit = Decimal("0.00")
    total_budget_spent = Decimal("0.00")
    for b in budgets:
        spent = calculate_budget_spent(db, b)
        limit_amt = Decimal(b.limit_amount) + (Decimal(b.rollover_amount) if b.rollover_enabled else Decimal("0.00"))
        total_budget_limit += limit_amt
        total_budget_spent += spent
        budget_vs_actual.append(
            {
                "name": b.name,
                "budget": float(limit_amt),
                "actual": float(spent),
                "utilization_percent": float(round((spent / limit_amt) * 100, 2)) if limit_amt > 0 else 0.0,
            }
        )
    overall_budget_util = float(round((total_budget_spent / total_budget_limit) * 100, 2)) if total_budget_limit > 0 else 0.0

    # Upcoming recurring payments (next 14 days)
    upcoming_rules = (
        db.query(RecurringRule)
        .filter(
            RecurringRule.user_id == user_id,
            RecurringRule.currency == currency,
            RecurringRule.is_active.is_(True),
            RecurringRule.next_payment_date >= today,
            RecurringRule.next_payment_date <= today + timedelta(days=14),
        )
        .order_by(RecurringRule.next_payment_date.asc())
        .limit(6)
        .all()
    )

    # Recent transactions
    recent_txs = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.currency == currency)
        .order_by(Transaction.transaction_date.desc())
        .limit(8)
        .all()
    )

    # Chart series
    monthly_series = []
    category_breakdown = []
    daily_heatmap = []

    if not df_all.empty:
        grouped_m = df_all.groupby(["month", "transaction_type"])["amount_float"].sum().unstack(fill_value=0.0)
        running_savings = 0.0
        for month_key in sorted(grouped_m.index):
            inc = float(round(grouped_m.loc[month_key].get("income", 0.0), 2))
            exp = float(round(grouped_m.loc[month_key].get("expense", 0.0), 2))
            net = round(inc - exp, 2)
            running_savings = round(running_savings + net, 2)
            monthly_series.append(
                {
                    "month": month_key,
                    "income": inc,
                    "expenses": exp,
                    "net_cash_flow": net,
                    "cumulative_savings": running_savings,
                }
            )

        cur_exp_df = df_all[
            (df_all["tx_dt"].dt.date >= eff_start)
            & (df_all["tx_dt"].dt.date <= eff_end)
            & (df_all["transaction_type"] == "expense")
        ]
        if not cur_exp_df.empty:
            cat_grp = (
                cur_exp_df.groupby(["category_name", "category_color"])["amount_float"]
                .sum()
                .reset_index()
                .sort_values("amount_float", ascending=False)
            )
            total_exp_val = float(cat_grp["amount_float"].sum()) or 1.0
            for _, row in cat_grp.iterrows():
                val = float(round(row["amount_float"], 2))
                category_breakdown.append(
                    {
                        "category": row["category_name"],
                        "color": row["category_color"],
                        "amount": val,
                        "percentage": round((val / total_exp_val) * 100, 2),
                    }
                )

            day_grp = cur_exp_df.groupby("day")["amount_float"].sum().reset_index().sort_values("day")
            daily_heatmap = [
                {"date": r["day"], "amount": float(round(r["amount_float"], 2))}
                for _, r in day_grp.iterrows()
            ]

    payload = {
        "currency": currency,
        "period": {"start_date": eff_start.isoformat(), "end_date": eff_end.isoformat()},
        "kpis": {
            "total_balance": float(total_balance),
            "monthly_income": float(monthly_income),
            "monthly_expenses": float(monthly_expenses),
            "net_cash_flow": float(net_cash_flow),
            "monthly_savings": float(max(net_cash_flow, Decimal("0.00"))),
            "savings_rate_percent": savings_rate,
            "budget_utilization_percent": overall_budget_util,
            "expense_growth_percent": expense_growth,
        },
        "charts": {
            "monthly_trends": monthly_series,
            "category_breakdown": category_breakdown,
            "daily_heatmap": daily_heatmap,
            "budget_vs_actual": budget_vs_actual,
        },
        "upcoming_recurring": [
            {
                "id": r.id,
                "name": r.name,
                "amount": float(r.amount),
                "currency": r.currency,
                "next_payment_date": r.next_payment_date.isoformat(),
                "subscription_type": r.subscription_type,
            }
            for r in upcoming_rules
        ],
        "recent_transactions": [
            {
                "id": t.id,
                "description": t.description,
                "merchant": t.merchant,
                "amount": float(t.amount),
                "transaction_type": t.transaction_type,
                "currency": t.currency,
                "category_name": t.category.name if t.category else "Uncategorized",
                "transaction_date": t.transaction_date.isoformat(),
            }
            for t in recent_txs
        ],
    }
    cache.set_json(cache_key, payload, ttl_seconds=30)
    return payload


def get_detailed_analytics(
    db: Session,
    user_id: str,
    currency: str = "INR",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> Dict[str, Any]:
    df = _load_transactions_df(db, user_id, currency, start_date, end_date)
    if df.empty:
        return {
            "currency": currency,
            "summary": {
                "total_income": 0.0,
                "total_expenses": 0.0,
                "net_cash_flow": 0.0,
                "savings_rate_percent": 0.0,
                "avg_daily_expense": 0.0,
                "transaction_count": 0,
            },
            "top_categories": [],
            "merchant_spending": [],
            "weekly_expenses": [],
            "monthly_cashflow": [],
            "financial_year_comparison": [],
        }

    exp_df = df[df["transaction_type"] == "expense"].copy()
    inc_df = df[df["transaction_type"] == "income"].copy()

    total_income = float(round(inc_df["amount_float"].sum(), 2))
    total_expenses = float(round(exp_df["amount_float"].sum(), 2))
    net_cf = round(total_income - total_expenses, 2)
    savings_rate = round((net_cf / total_income) * 100, 2) if total_income > 0 else 0.0

    days_span = max(1, (df["tx_dt"].max().date() - df["tx_dt"].min().date()).days + 1)
    avg_daily_exp = round(total_expenses / days_span, 2)

    top_cats = []
    if not exp_df.empty:
        cat_agg = (
            exp_df.groupby("category_name")["amount_float"]
            .agg(["sum", "count", "mean"])
            .reset_index()
            .sort_values("sum", ascending=False)
        )
        for _, r in cat_agg.iterrows():
            top_cats.append(
                {
                    "category": r["category_name"],
                    "total": round(float(r["sum"]), 2),
                    "count": int(r["count"]),
                    "average": round(float(r["mean"]), 2),
                    "share_percent": round((float(r["sum"]) / total_expenses) * 100, 2) if total_expenses > 0 else 0.0,
                }
            )

    merchant_spending = []
    if not exp_df.empty:
        exp_df["merchant_clean"] = exp_df["merchant"].fillna("Unknown Merchant")
        m_agg = (
            exp_df.groupby("merchant_clean")["amount_float"]
            .agg(["sum", "count"])
            .reset_index()
            .sort_values("sum", ascending=False)
            .head(10)
        )
        merchant_spending = [
            {"merchant": r["merchant_clean"], "total": round(float(r["sum"]), 2), "count": int(r["count"])}
            for _, r in m_agg.iterrows()
        ]

    weekly_expenses = []
    if not exp_df.empty:
        exp_df["week"] = exp_df["tx_dt"].dt.tz_convert(None).dt.to_period("W").astype(str)
        w_agg = exp_df.groupby("week")["amount_float"].sum().reset_index().sort_values("week")
        weekly_expenses = [{"week": r["week"], "expenses": round(float(r["amount_float"]), 2)} for _, r in w_agg.iterrows()]

    m_cf = df.groupby(["month", "transaction_type"])["amount_float"].sum().unstack(fill_value=0.0)
    monthly_cashflow = []
    for m in sorted(m_cf.index):
        inc = round(float(m_cf.loc[m].get("income", 0.0)), 2)
        exp = round(float(m_cf.loc[m].get("expense", 0.0)), 2)
        monthly_cashflow.append(
            {
                "month": m,
                "income": inc,
                "expenses": exp,
                "net_cash_flow": round(inc - exp, 2),
                "savings_rate_percent": round(((inc - exp) / inc) * 100, 2) if inc > 0 else 0.0,
            }
        )

    # Indian Financial Year (April - March)
    df["fy"] = np.where(
        df["tx_dt"].dt.month >= 4,
        "FY " + df["tx_dt"].dt.year.astype(str) + "-" + (df["tx_dt"].dt.year + 1).astype(str).str[-2:],
        "FY " + (df["tx_dt"].dt.year - 1).astype(str) + "-" + df["tx_dt"].dt.year.astype(str).str[-2:],
    )
    fy_grp = df.groupby(["fy", "transaction_type"])["amount_float"].sum().unstack(fill_value=0.0)
    fy_comparison = [
        {
            "financial_year": fy,
            "income": round(float(fy_grp.loc[fy].get("income", 0.0)), 2),
            "expenses": round(float(fy_grp.loc[fy].get("expense", 0.0)), 2),
        }
        for fy in sorted(fy_grp.index)
    ]

    return {
        "currency": currency,
        "summary": {
            "total_income": total_income,
            "total_expenses": total_expenses,
            "net_cash_flow": net_cf,
            "savings_rate_percent": savings_rate,
            "avg_daily_expense": avg_daily_exp,
            "transaction_count": int(len(df)),
        },
        "top_categories": top_cats,
        "merchant_spending": merchant_spending,
        "weekly_expenses": weekly_expenses,
        "monthly_cashflow": monthly_cashflow,
        "financial_year_comparison": fy_comparison,
    }


def generate_deterministic_insights(db: Session, user_id: str, currency: str = "INR") -> List[Dict[str, Any]]:
    """Produce personalized deterministic insights strictly from recorded calculations."""
    today = datetime.now(timezone.utc).date()
    cur_start = today.replace(day=1)
    prev_end = cur_start - timedelta(days=1)
    prev_start = prev_end.replace(day=1)

    df = _load_transactions_df(db, user_id, currency, start_date=prev_start, end_date=today)
    insights: List[Dict[str, Any]] = []

    if df.empty:
        return [
            {
                "id": "no-data",
                "severity": "info",
                "title": "Add transactions to unlock personalized insights",
                "detail": "Once income and expense entries are recorded, FinTrackK computes spending trends, subscription share, and savings comparisons automatically.",
                "disclaimer": "Deterministic analysis of recorded ledger data; not professional financial advice.",
            }
        ]

    cur_df = df[df["tx_dt"].dt.date >= cur_start]
    prev_df = df[(df["tx_dt"].dt.date >= prev_start) & (df["tx_dt"].dt.date <= prev_end)]

    # 1. Category MoM comparison
    cur_cat = cur_df[cur_df["transaction_type"] == "expense"].groupby("category_name")["amount_float"].sum()
    prev_cat = prev_df[prev_df["transaction_type"] == "expense"].groupby("category_name")["amount_float"].sum()
    for cat_name, cur_val in cur_cat.items():
        prev_val = float(prev_cat.get(cat_name, 0.0))
        if prev_val > 0:
            pct = round(((float(cur_val) - prev_val) / prev_val) * 100, 1)
            if pct >= 15:
                insights.append(
                    {
                        "id": f"cat-up-{cat_name}",
                        "severity": "warning",
                        "title": f"{cat_name} expenditure increased by {pct}%",
                        "detail": f"Current month {cat_name} spending is {cur_val:.2f} {currency} compared with {prev_val:.2f} {currency} last month.",
                        "disclaimer": "Deterministic ledger comparison; not financial advice.",
                    }
                )

    # 2. Savings comparison
    cur_sav = float(cur_df[cur_df["transaction_type"] == "income"]["amount_float"].sum() - cur_df[cur_df["transaction_type"] == "expense"]["amount_float"].sum())
    prev_sav = float(prev_df[prev_df["transaction_type"] == "income"]["amount_float"].sum() - prev_df[prev_df["transaction_type"] == "expense"]["amount_float"].sum())
    if prev_sav != 0:
        diff = round(cur_sav - prev_sav, 2)
        direction = "increased" if diff >= 0 else "decreased"
        insights.append(
            {
                "id": "savings-delta",
                "severity": "success" if diff >= 0 else "warning",
                "title": f"Monthly net savings {direction} by {abs(diff):.2f} {currency}",
                "detail": f"Net cash flow this month is {cur_sav:.2f} {currency} versus {prev_sav:.2f} {currency} last month.",
                "disclaimer": "Deterministic ledger comparison; not financial advice.",
            }
        )

    # 3. Subscription share of monthly expenses
    cur_total_exp = float(cur_df[cur_df["transaction_type"] == "expense"]["amount_float"].sum())
    if cur_total_exp > 0:
        rules = (
            db.query(RecurringRule)
            .filter(RecurringRule.user_id == user_id, RecurringRule.currency == currency, RecurringRule.is_active.is_(True))
            .all()
        )
        monthly_sub = 0.0
        for r in rules:
            amt = float(r.amount)
            if r.frequency == "weekly":
                monthly_sub += amt * 4.33
            elif r.frequency == "monthly":
                monthly_sub += amt
            elif r.frequency == "quarterly":
                monthly_sub += amt / 3.0
            elif r.frequency == "annual":
                monthly_sub += amt / 12.0
        if monthly_sub > 0:
            share = round((monthly_sub / cur_total_exp) * 100, 1)
            insights.append(
                {
                    "id": "sub-share",
                    "severity": "info",
                    "title": f"Recurring commitments represent {share}% of current monthly expenses",
                    "detail": f"Active recurring subscriptions equal approximately {monthly_sub:.2f} {currency}/month against {cur_total_exp:.2f} {currency} spent this month.",
                    "disclaimer": "Deterministic ledger comparison; not financial advice.",
                }
            )

    # 4. Budget alerts approaching limit
    budgets = db.query(Budget).filter(Budget.user_id == user_id, Budget.currency == currency, Budget.is_active.is_(True)).all()
    for b in budgets:
        spent = float(calculate_budget_spent(db, b))
        limit = float(b.limit_amount)
        if limit > 0:
            pct = round((spent / limit) * 100, 1)
            if pct >= 75:
                insights.append(
                    {
                        "id": f"budget-{b.id}",
                        "severity": "danger" if pct >= 100 else "warning",
                        "title": f"Budget '{b.name}' is at {pct}% utilization",
                        "detail": f"Spent {spent:.2f} {currency} out of {limit:.2f} {currency} configured limit.",
                        "disclaimer": "Deterministic ledger comparison; not financial advice.",
                    }
                )

    return insights
