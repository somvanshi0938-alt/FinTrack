"""Branded PDF financial report generation with Matplotlib charts and ReportLab."""

from datetime import date, datetime, timezone
import io
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.finance import Transaction
from app.models.user import User
from app.services.analytics_service import get_detailed_analytics
from app.services.finance_service import calculate_budget_spent
from app.models.planning import Budget


def _render_category_chart(top_categories: list[dict], currency: str) -> Optional[io.BytesIO]:
    if not top_categories:
        return None
    top = top_categories[:6]
    labels = [c["category"] for c in top]
    values = [c["total"] for c in top]

    fig, ax = plt.subplots(figsize=(6.2, 2.8), dpi=140)
    bars = ax.barh(labels[::-1], values[::-1], color="#0D9488", height=0.55)
    ax.set_title(f"Top Expense Categories ({currency})", fontsize=10, fontweight="bold", color="#0F172A")
    ax.set_xlabel(f"Amount ({currency})", fontsize=8)
    ax.tick_params(axis="both", labelsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    for bar in bars:
        w = bar.get_width()
        ax.text(w, bar.get_y() + bar.get_height() / 2, f" {w:,.0f}", va="center", fontsize=7.5, color="#334155")
    plt.tight_layout()
    img_buf = io.BytesIO()
    fig.savefig(img_buf, format="png")
    plt.close(fig)
    img_buf.seek(0)
    return img_buf


def _render_cashflow_chart(monthly_cashflow: list[dict], currency: str) -> Optional[io.BytesIO]:
    if not monthly_cashflow:
        return None
    months = [m["month"] for m in monthly_cashflow[-6:]]
    incomes = [m["income"] for m in monthly_cashflow[-6:]]
    expenses = [m["expenses"] for m in monthly_cashflow[-6:]]

    x = range(len(months))
    width = 0.35
    fig, ax = plt.subplots(figsize=(6.2, 2.6), dpi=140)
    ax.bar([i - width / 2 for i in x], incomes, width, label="Income", color="#10B981")
    ax.bar([i + width / 2 for i in x], expenses, width, label="Expenses", color="#0F172A")
    ax.set_xticks(list(x))
    ax.set_xticklabels(months, fontsize=8)
    ax.set_title(f"Income vs Expenses ({currency})", fontsize=10, fontweight="bold", color="#0F172A")
    ax.tick_params(axis="y", labelsize=8)
    ax.legend(fontsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    img_buf = io.BytesIO()
    fig.savefig(img_buf, format="png")
    plt.close(fig)
    img_buf.seek(0)
    return img_buf


def generate_financial_report_pdf(
    db: Session,
    *,
    user: User,
    report_type: str = "monthly",
    currency: str = "INR",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> bytes:
    """Build a polished PDF report strictly from the authenticated user's records."""
    today = datetime.now(timezone.utc).date()
    eff_end = end_date or today
    eff_start = start_date or (eff_end.replace(day=1) if report_type == "monthly" else date(eff_end.year, 1, 1))

    analytics = get_detailed_analytics(db, user.id, currency=currency, start_date=eff_start, end_date=eff_end)
    summary = analytics["summary"]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.4 * cm, bottomMargin=1.4 * cm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("FinTrackTitle", parent=styles["Heading1"], textColor=colors.HexColor("#0F172A"), fontSize=18, spaceAfter=4)
    sub_style = ParagraphStyle("FinTrackSub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=9.5, spaceAfter=12)
    h2_style = ParagraphStyle("FinTrackH2", parent=styles["Heading2"], textColor=colors.HexColor("#0F172A"), fontSize=12, spaceBefore=10, spaceAfter=6)

    elements = [
        Paragraph("FinTrackK — Personal Finance & Analytics Report", title_style),
        Paragraph(
            f"Prepared for: <b>{user.full_name}</b> ({user.email}) | Period: <b>{eff_start.isoformat()} to {eff_end.isoformat()}</b> | Currency: <b>{currency}</b><br/>Generated at: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            sub_style,
        ),
    ]

    # Executive Summary Table
    summary_data = [
        ["Metric", "Value", "Metric", "Value"],
        [
            "Total Income",
            f"{summary['total_income']:,.2f} {currency}",
            "Total Expenses",
            f"{summary['total_expenses']:,.2f} {currency}",
        ],
        [
            "Net Cash Flow",
            f"{summary['net_cash_flow']:,.2f} {currency}",
            "Savings Rate",
            f"{summary['savings_rate_percent']}%",
        ],
        [
            "Avg Daily Expense",
            f"{summary['avg_daily_expense']:,.2f} {currency}",
            "Recorded Transactions",
            str(summary["transaction_count"]),
        ],
    ]
    summary_table = Table(summary_data, colWidths=[3.8 * cm, 4.7 * cm, 4.0 * cm, 4.7 * cm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 10))

    # Charts
    cat_img = _render_category_chart(analytics["top_categories"], currency)
    if cat_img:
        elements.append(Image(cat_img, width=15.5 * cm, height=7.0 * cm))
        elements.append(Spacer(1, 6))

    cf_img = _render_cashflow_chart(analytics["monthly_cashflow"], currency)
    if cf_img:
        elements.append(Image(cf_img, width=15.5 * cm, height=6.5 * cm))
        elements.append(Spacer(1, 8))

    # Budget Performance
    budgets = db.query(Budget).filter(Budget.user_id == user.id, Budget.currency == currency).all()
    if budgets:
        elements.append(Paragraph("Budget Performance", h2_style))
        b_rows = [["Budget Name", "Period", "Limit", "Spent", "Utilization"]]
        for b in budgets[:12]:
            spent = calculate_budget_spent(db, b)
            util = round((float(spent) / float(b.limit_amount)) * 100, 1) if b.limit_amount > 0 else 0.0
            b_rows.append([b.name, f"{b.start_date}..{b.end_date}", f"{b.limit_amount:,.2f}", f"{spent:,.2f}", f"{util}%"])
        b_table = Table(b_rows, colWidths=[4.8 * cm, 4.4 * cm, 2.8 * cm, 2.8 * cm, 2.4 * cm])
        b_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0D9488")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elements.append(b_table)
        elements.append(Spacer(1, 8))

    # Recent Transactions Summary
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user.id,
            Transaction.currency == currency,
            Transaction.transaction_date >= datetime.combine(eff_start, datetime.min.time(), tzinfo=timezone.utc),
            Transaction.transaction_date <= datetime.combine(eff_end, datetime.max.time(), tzinfo=timezone.utc),
        )
        .order_by(Transaction.transaction_date.desc())
        .limit(20)
        .all()
    )
    if txs:
        elements.append(Paragraph("Recent Transactions (Up to 20)", h2_style))
        t_rows = [["Date", "Type", "Category", "Description", "Amount"]]
        for t in txs:
            t_rows.append(
                [
                    t.transaction_date.strftime("%Y-%m-%d"),
                    t.transaction_type,
                    t.category.name if t.category else "Uncategorized",
                    t.description[:36],
                    f"{t.amount:,.2f}",
                ]
            )
        t_table = Table(t_rows, colWidths=[2.4 * cm, 2.2 * cm, 3.2 * cm, 6.4 * cm, 3.0 * cm])
        t_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(t_table)

    elements.append(Spacer(1, 12))
    elements.append(
        Paragraph(
            "Disclaimer: FinTrackK generates reports strictly from user-recorded financial ledger entries for personal analytics and educational decision support.",
            sub_style,
        )
    )
    doc.build(elements)
    buf.seek(0)
    return buf.getvalue()
