"""ML categorization, CSV import deduplication, chronological forecasting, and anomaly detection tests."""

from datetime import datetime, timezone
from pathlib import Path

from tests.conftest import auth_headers, register_user


def test_ml_categorizer_prediction_and_feedback(client):
    user = register_user(client, "ml@example.com")
    headers = auth_headers(user["access_token"])

    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Bank", "account_type": "bank", "opening_balance": "20000.00"},
        headers=headers,
    ).json()

    pred = client.post(
        "/api/v1/transactions/categorize-preview",
        json={"description": "UPI/SWIGGY/DINNER ORDER", "merchant": "Swiggy"},
        headers=headers,
    )
    assert pred.status_code == 200
    assert pred.json()["predicted_category"] == "Food and Dining"
    assert pred.json()["confidence"] >= 0.55

    metrics = client.get("/api/v1/ml/categorizer-metrics", headers=headers).json()
    assert metrics["test_accuracy"] > 0.85
    assert "confusion_matrix" in metrics

    # Create transaction with auto-categorization, then correct category to test feedback capture
    tx = client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"],
            "amount": "450.00",
            "transaction_type": "expense",
            "merchant": "Swiggy",
            "description": "UPI/SWIGGY/GROCERY",
            "transaction_date": "2026-11-05T12:00:00Z",
        },
        headers=headers,
    ).json()
    cats = {c["name"]: c["id"] for c in client.get("/api/v1/transactions/categories", headers=headers).json()}
    patch_resp = client.patch(
        f"/api/v1/transactions/{tx['id']}",
        json={"category_id": cats["Shopping"]},
        headers=headers,
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["category_name"] == "Shopping"


def test_csv_import_deduplication_and_error_reporting(client):
    user = register_user(client, "csv@example.com")
    headers = auth_headers(user["access_token"])
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Import Bank", "account_type": "bank", "opening_balance": "10000.00"},
        headers=headers,
    ).json()

    csv_content = (
        "Date,Narration,Merchant,Debit,Credit,PaymentMethod\n"
        "2026-11-01,Salary Credit,TechCorp,,50000.00,bank_transfer\n"
        "2026-11-02,Swiggy Order,Swiggy,450.00,,upi\n"
        "bad-date,Broken Row,Store,100.00,,upi\n"
    ).encode("utf-8")

    preview = client.post(
        "/api/v1/imports/preview",
        files={"file": ("stmt.csv", csv_content, "text/csv")},
        headers=headers,
    )
    assert preview.status_code == 200
    assert "Narration" in preview.json()["headers"]

    imp = client.post(
        "/api/v1/imports",
        data={
            "account_id": acc["id"],
            "column_mapping": '{"date":"Date","description":"Narration","merchant":"Merchant","debit":"Debit","credit":"Credit","payment_method":"PaymentMethod"}',
        },
        files={"file": ("stmt.csv", csv_content, "text/csv")},
        headers=headers,
    )
    assert imp.status_code == 201
    job = imp.json()
    assert job["imported_rows"] == 2
    assert job["failed_rows"] == 1

    # Duplicate exact file checksum rejected
    dup = client.post(
        "/api/v1/imports",
        data={"account_id": acc["id"], "column_mapping": "{}"},
        files={"file": ("stmt.csv", csv_content, "text/csv")},
        headers=headers,
    )
    assert dup.status_code == 409

    # Download error CSV
    err_csv = client.get(f"/api/v1/imports/{job['id']}/errors", headers=headers)
    assert err_csv.status_code == 200
    assert "Broken Row" in err_csv.text


def test_forecasting_and_anomaly_detection(client):
    user = register_user(client, "forecast@example.com")
    headers = auth_headers(user["access_token"])
    acc = client.post(
        "/api/v1/accounts",
        json={"name": "Bank", "account_type": "bank", "opening_balance": "100000.00"},
        headers=headers,
    ).json()

    # Insufficient data check first
    f_empty = client.get("/api/v1/forecasts", headers=headers).json()
    assert f_empty["status"] == "insufficient_data"

    # Seed 5 months of history + 1 clear anomaly
    months = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
    for idx, ym in enumerate(months):
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc["id"],
                "amount": str(5000 + idx * 300),
                "transaction_type": "expense",
                "merchant": "DMart",
                "description": f"Monthly groceries {ym}",
                "transaction_date": f"{ym}-10T10:00:00Z",
            },
            headers=headers,
        )
    # Add normal small expenses + 1 spike
    for d in ("11", "12", "13"):
        client.post(
            "/api/v1/transactions",
            json={
                "account_id": acc["id"],
                "amount": "350.00",
                "transaction_type": "expense",
                "merchant": "Swiggy",
                "description": f"Lunch {d}",
                "transaction_date": f"2026-10-{d}T12:00:00Z",
            },
            headers=headers,
        )
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": acc["id"],
            "amount": "65000.00",
            "transaction_type": "expense",
            "merchant": "Croma",
            "description": "Large unexpected electronics spike",
            "transaction_date": "2026-10-20T15:00:00Z",
        },
        headers=headers,
    )

    forecast = client.get("/api/v1/forecasts?horizon_months=3", headers=headers).json()
    assert forecast["status"] == "ready"
    assert len(forecast["forecast"]) == 3
    assert len(forecast["model_comparison"]) == 3
    assert forecast["evaluation"]["rmse"] >= 0

    anomalies = client.post("/api/v1/anomalies/scan", headers=headers).json()
    assert len(anomalies) >= 1
    reviewed = client.patch(
        f"/api/v1/anomalies/{anomalies[0]['id']}/review",
        json={"review_status": "reviewed"},
        headers=headers,
    ).json()
    assert reviewed["review_status"] == "reviewed"
