"""Financial ledger invariants, atomic transfers, concurrency, budgets, goals, and recurring rules."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from tests.conftest import auth_headers, register_user


def test_account_balance_invariants_and_atomic_transfers(client):
    user = register_user(client, "ledger@example.com")
    headers = auth_headers(user["access_token"])

    a1 = client.post(
        "/api/v1/accounts",
        json={"name": "Salary Bank", "account_type": "bank", "currency": "INR", "opening_balance": "50000.00"},
        headers=headers,
    ).json()
    a2 = client.post(
        "/api/v1/accounts",
        json={"name": "Wallet", "account_type": "digital_wallet", "currency": "INR", "opening_balance": "2000.00"},
        headers=headers,
    ).json()
    usd_acc = client.post(
        "/api/v1/accounts",
        json={"name": "USD Card", "account_type": "credit_card", "currency": "USD", "opening_balance": "500.00"},
        headers=headers,
    ).json()

    # Income & Expense
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": a1["id"],
            "amount": "10000.00",
            "transaction_type": "income",
            "description": "Freelance payout",
            "transaction_date": "2026-11-05T10:00:00Z",
        },
        headers=headers,
    )
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": a1["id"],
            "amount": "2500.50",
            "transaction_type": "expense",
            "description": "Swiggy order",
            "transaction_date": "2026-11-06T12:00:00Z",
        },
        headers=headers,
    )

    # Atomic transfer
    t_resp = client.post(
        "/api/v1/accounts/transfers",
        json={"from_account_id": a1["id"], "to_account_id": a2["id"], "amount": "5000.00", "description": "Topup"},
        headers=headers,
    )
    assert t_resp.status_code == 201

    # Cross-currency transfer blocked
    bad_transfer = client.post(
        "/api/v1/accounts/transfers",
        json={"from_account_id": a1["id"], "to_account_id": usd_acc["id"], "amount": "100.00"},
        headers=headers,
    )
    assert bad_transfer.status_code == 400

    accounts = {a["id"]: a for a in client.get("/api/v1/accounts", headers=headers).json()}
    # 50000 + 10000 - 2500.50 - 5000 = 52499.50
    assert float(accounts[a1["id"]]["current_balance"]) == 52499.50
    # 2000 + 5000 = 7000.00
    assert float(accounts[a2["id"]]["current_balance"]) == 7000.00

    # Dashboard must NOT count internal transfer as income or expense
    dash = client.get(
        "/api/v1/dashboard?currency=INR&start_date=2026-11-01&end_date=2026-11-30",
        headers=headers,
    ).json()
    assert dash["kpis"]["monthly_income"] == 10000.0
    assert dash["kpis"]["monthly_expenses"] == 2500.5


def test_concurrent_transactions_preserve_exact_balance(client):
    user = register_user(client, "concurrent@example.com")
    headers = auth_headers(user["access_token"])
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Main", "account_type": "bank", "currency": "INR", "opening_balance": "10000.00"},
        headers=headers,
    ).json()

    def post_expense(idx: int):
        return client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc["id"],
                "amount": "100.00",
                "transaction_type": "expense",
                "description": f"Concurrent purchase {idx}",
                "transaction_date": "2026-11-10T10:00:00Z",
            },
            headers=headers,
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(post_expense, range(8)))

    assert all(code == 201 for code in results)
    # Reconcile/verify exact transaction sum via statement endpoint
    accounts = client.get("/api/v1/accounts", headers=headers).json()
    assert len(accounts) == 1
    assert float(accounts[0]["current_balance"]) == 9200.00


def test_budgets_goals_and_idempotent_recurring_rules(client):
    user = register_user(client, "planning@example.com")
    headers = auth_headers(user["access_token"])

    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Primary", "account_type": "bank", "currency": "INR", "opening_balance": "50000.00"},
        headers=headers,
    ).json()
    cats = {c["name"]: c["id"] for c in client.get("/api/v1/transactions/categories", headers=headers).json()}

    # Budget
    b = client.post(
        "/api/v1/budgets",
        json={
            "name": "Food Cap",
            "category_id": cats["Food and Dining"],
            "period_type": "monthly",
            "limit_amount": "1000.00",
            "currency": "INR",
            "start_date": "2026-11-01",
            "end_date": "2026-11-30",
        },
        headers=headers,
    ).json()

    # Expense hitting 80% triggers 50% and 75% alerts
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"],
            "category_id": cats["Food and Dining"],
            "amount": "800.00",
            "transaction_type": "expense",
            "description": "Swiggy group dinner",
            "transaction_date": "2026-11-12T19:00:00Z",
        },
        headers=headers,
    )
    budgets = client.get("/api/v1/budgets", headers=headers).json()
    assert budgets[0]["id"] == b["id"]
    assert float(budgets[0]["utilization_percent"]) == 80.0
    assert 50 in budgets[0]["triggered_thresholds"]
    assert 75 in budgets[0]["triggered_thresholds"]

    # Savings goal & contribution
    goal = client.post(
        "/api/v1/goals",
        json={
            "name": "Laptop Fund",
            "category": "Laptop Purchase",
            "target_amount": "50000.00",
            "target_date": (date.today() + timedelta(days=180)).isoformat(),
        },
        headers=headers,
    ).json()
    updated_goal = client.post(
        f"/api/v1/goals/{goal['id']}/contributions",
        json={"account_id": acc["id"], "amount": "15000.00", "note": "First deposit"},
        headers=headers,
    ).json()
    assert float(updated_goal["progress_percent"]) == 30.0
    assert float(updated_goal["estimated_monthly_contribution"]) > 0

    # Idempotent recurring payment rule due today
    due_today = date.today().isoformat()
    client.post(
        "/api/v1/subscriptions",
        json={
            "account_id": acc["id"],
            "category_id": cats["Subscriptions"],
            "name": "Spotify Student",
            "subscription_type": "ott",
            "amount": "119.00",
            "frequency": "monthly",
            "next_payment_date": due_today,
            "auto_record_ledger": True,
        },
        headers=headers,
    )
    run1 = client.post("/api/v1/subscriptions/process-due", headers=headers).json()
    run2 = client.post("/api/v1/subscriptions/process-due", headers=headers).json()
    assert run1["processed_occurrences"] == 1
    assert run2["processed_occurrences"] == 0
