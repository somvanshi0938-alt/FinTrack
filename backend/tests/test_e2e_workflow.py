"""End-to-end backend workflow test: Register -> Account -> Income -> Expense -> Budget -> Import -> Analytics -> PDF."""

from pathlib import Path
from tests.conftest import auth_headers, register_user


def test_full_end_to_end_finance_workflow(client):
    # 1. Register
    reg = register_user(client, "e2e@fintrackk.dev", name="E2E Analyst")
    headers = auth_headers(reg["access_token"])

    # 2. Create Account
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "HDFC Savings", "account_type": "bank", "currency": "INR", "opening_balance": "15000.00"},
        headers=headers,
    ).json()

    # 3. Add Income
    inc = client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"],
            "amount": "60000.00",
            "transaction_type": "income",
            "merchant": "TechCorp",
            "description": "NEFT Monthly Salary",
            "transaction_date": "2026-11-01T09:00:00Z",
        },
        headers=headers,
    )
    assert inc.status_code == 201

    # 4. Add Expense
    exp = client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"],
            "amount": "1200.00",
            "transaction_type": "expense",
            "merchant": "Swiggy",
            "description": "Swiggy dinner party",
            "transaction_date": "2026-11-05T20:00:00Z",
        },
        headers=headers,
    )
    assert exp.status_code == 201

    # 5. Create Budget
    cats = {c["name"]: c["id"] for c in client.get("/api/v1/transactions/categories", headers=headers).json()}
    budget = client.post(
        "/api/v1/budgets",
        json={
            "name": "Dining Monthly",
            "category_id": cats["Food and Dining"],
            "period_type": "monthly",
            "limit_amount": "5000.00",
            "start_date": "2026-11-01",
            "end_date": "2026-11-30",
        },
        headers=headers,
    )
    assert budget.status_code == 201

    # 6. Import Sample Indian CSV
    sample_csv = Path(__file__).resolve().parents[2] / "ml" / "datasets" / "sample_indian_bank_statement.csv"
    imp = client.post(
        "/api/v1/imports",
        data={
            "account_id": acc["id"],
            "column_mapping": '{"date":"Date","description":"Narration","merchant":"Merchant","debit":"Debit","credit":"Credit","payment_method":"PaymentMethod"}',
        },
        files={"file": ("sample_indian_bank_statement.csv", sample_csv.read_bytes(), "text/csv")},
        headers=headers,
    )
    assert imp.status_code == 201
    assert imp.json()["imported_rows"] == 16

    # 7. View Analytics & Insights
    analytics = client.get("/api/v1/analytics/expenses?start_date=2026-11-01&end_date=2026-11-30", headers=headers)
    assert analytics.status_code == 200
    assert analytics.json()["summary"]["transaction_count"] == 18

    insights = client.get("/api/v1/insights", headers=headers)
    assert insights.status_code == 200
    assert len(insights.json()["insights"]) >= 1

    # 8. Generate PDF Report
    pdf_resp = client.get(
        "/api/v1/reports/pdf?report_type=monthly&start_date=2026-11-01&end_date=2026-11-30",
        headers=headers,
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content[:4] == b"%PDF"

    # 9. Infrastructure endpoints
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    assert client.get("/metrics").status_code == 200
