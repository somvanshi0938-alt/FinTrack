"""Expense forecasting (chronological backtesting) and Isolation Forest + IQR anomaly detection."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sqlalchemy.orm import Session

from app.models.finance import Transaction, TransactionCategory
from app.models.intelligence import AnomalyRecord, FinancialForecast
from app.services.finance_service import create_notification_once

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.evaluation.evaluate import compute_mae, compute_rmse  # noqa: E402


def _next_month_labels(last_ym: str, horizon: int) -> List[str]:
    year, month = map(int, last_ym.split("-"))
    labels = []
    for _ in range(horizon):
        month += 1
        if month > 12:
            month = 1
            year += 1
        labels.append(f"{year:04d}-{month:02d}")
    return labels


def _simple_exp_smoothing(series: np.ndarray, alpha: float = 0.4) -> float:
    level = float(series[0])
    for val in series[1:]:
        level = alpha * float(val) + (1.0 - alpha) * level
    return level


def generate_expense_forecast(
    db: Session,
    user_id: str,
    currency: str = "INR",
    horizon_months: int = 3,
    category_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Chronologically backtest baseline vs Moving Average vs Exponential Smoothing without leakage."""
    q = (
        db.query(Transaction.amount, Transaction.transaction_type, Transaction.transaction_date, TransactionCategory.name)
        .outerjoin(TransactionCategory, Transaction.category_id == TransactionCategory.id)
        .filter(
            Transaction.user_id == user_id,
            Transaction.currency == currency,
            Transaction.is_reversed.is_(False),
            Transaction.transaction_type.in_(["income", "expense"]),
        )
    )
    rows = q.order_by(Transaction.transaction_date.asc()).all()

    if not rows:
        return {
            "status": "insufficient_data",
            "currency": currency,
            "category": category_name or "ALL",
            "message": "No historical transactions found. Record at least 4 months of expense history to generate a reliable forecast.",
            "history": [],
            "forecast": [],
            "model_comparison": [],
        }

    df = pd.DataFrame(rows, columns=["amount", "transaction_type", "transaction_date", "category_name"])
    df["amount"] = df["amount"].astype(float)
    df["month"] = pd.to_datetime(df["transaction_date"], utc=True).dt.strftime("%Y-%m")
    df["category_name"] = df["category_name"].fillna("Uncategorized")

    exp_df = df[df["transaction_type"] == "expense"]
    if category_name and category_name != "ALL":
        exp_df = exp_df[exp_df["category_name"] == category_name]

    monthly_exp = exp_df.groupby("month")["amount"].sum().sort_index()
    monthly_inc = df[df["transaction_type"] == "income"].groupby("month")["amount"].sum().sort_index()

    if len(monthly_exp) < 4:
        return {
            "status": "insufficient_data",
            "currency": currency,
            "category": category_name or "ALL",
            "months_available": int(len(monthly_exp)),
            "message": f"Only {len(monthly_exp)} month(s) of expense data available for '{category_name or 'ALL'}'. At least 4 months are required for chronological backtesting and uncertainty estimation.",
            "history": [{"month": m, "actual_expense": round(float(v), 2)} for m, v in monthly_exp.items()],
            "forecast": [],
            "model_comparison": [],
        }

    values = monthly_exp.values.astype(float)
    months = list(monthly_exp.index)

    # Walk-forward chronological backtest (no future leakage)
    naive_preds, naive_actuals = [], []
    ma_preds, ma_actuals = [], []
    ses_preds, ses_actuals = [], []

    for idx in range(2, len(values)):
        hist = values[:idx]
        actual = float(values[idx])
        naive_preds.append(float(hist[-1]))
        naive_actuals.append(actual)

        window = hist[-3:] if len(hist) >= 3 else hist
        ma_preds.append(float(np.mean(window)))
        ma_actuals.append(actual)

        ses_preds.append(_simple_exp_smoothing(hist, alpha=0.45))
        ses_actuals.append(actual)

    candidates = [
        {
            "model": "naive_last_month_baseline",
            "mae": round(compute_mae(np.array(naive_actuals), np.array(naive_preds)), 2),
            "rmse": round(compute_rmse(np.array(naive_actuals), np.array(naive_preds)), 2),
            "next_val": float(values[-1]),
        },
        {
            "model": "moving_average_3m",
            "mae": round(compute_mae(np.array(ma_actuals), np.array(ma_preds)), 2),
            "rmse": round(compute_rmse(np.array(ma_actuals), np.array(ma_preds)), 2),
            "next_val": float(np.mean(values[-3:])),
        },
        {
            "model": "exponential_smoothing_ses",
            "mae": round(compute_mae(np.array(ses_actuals), np.array(ses_preds)), 2),
            "rmse": round(compute_rmse(np.array(ses_actuals), np.array(ses_preds)), 2),
            "next_val": _simple_exp_smoothing(values, alpha=0.45),
        },
    ]

    champion = min(candidates, key=lambda c: (c["rmse"], c["mae"]))
    residual_std = champion["rmse"] if champion["rmse"] > 0 else float(np.std(values)) * 0.15

    # Projected income baseline for projected cash flow
    avg_income = float(np.mean(monthly_inc.values[-3:])) if len(monthly_inc) > 0 else 0.0

    future_months = _next_month_labels(months[-1], horizon_months)
    forecast_points = []
    rolling_series = list(values)
    for step, fm in enumerate(future_months, start=1):
        if champion["model"] == "moving_average_3m":
            pred = float(np.mean(rolling_series[-3:]))
        elif champion["model"] == "exponential_smoothing_ses":
            pred = _simple_exp_smoothing(np.array(rolling_series), alpha=0.45)
        else:
            pred = float(rolling_series[-1])
        rolling_series.append(pred)
        band = 1.28 * residual_std * np.sqrt(step)  # ~80% interval widening over horizon
        forecast_points.append(
            {
                "month": fm,
                "predicted_expense": round(max(0.0, pred), 2),
                "lower_bound": round(max(0.0, pred - band), 2),
                "upper_bound": round(max(0.0, pred + band), 2),
                "projected_income": round(avg_income, 2),
                "projected_cash_flow": round(avg_income - max(0.0, pred), 2),
            }
        )

    record = FinancialForecast(
        user_id=user_id,
        currency=currency,
        category_name=category_name or "ALL",
        selected_model=champion["model"],
        mae=champion["mae"],
        rmse=champion["rmse"],
        horizon_months=horizon_months,
        forecast_json=json.dumps(forecast_points),
    )
    db.add(record)
    db.commit()

    return {
        "status": "ready",
        "currency": currency,
        "category": category_name or "ALL",
        "selected_model": champion["model"],
        "evaluation": {"mae": champion["mae"], "rmse": champion["rmse"], "backtest_points": len(values) - 2},
        "model_comparison": [{"model": c["model"], "mae": c["mae"], "rmse": c["rmse"]} for c in candidates],
        "history": [{"month": m, "actual_expense": round(float(v), 2)} for m, v in zip(months, values)],
        "forecast": forecast_points,
        "disclaimer": "Forecasts are statistical estimates based on historical spending and are not financial guarantees.",
    }


def detect_anomalies(db: Session, user_id: str, currency: str = "INR") -> List[AnomalyRecord]:
    """Run Isolation Forest + IQR + rule-based anomaly detection on user expense transactions."""
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.user_id == user_id,
            Transaction.currency == currency,
            Transaction.transaction_type == "expense",
            Transaction.is_reversed.is_(False),
        )
        .order_by(Transaction.transaction_date.asc())
        .all()
    )
    if len(txs) < 5:
        return (
            db.query(AnomalyRecord)
            .filter(AnomalyRecord.user_id == user_id)
            .order_by(AnomalyRecord.detected_at.desc())
            .all()
        )

    amounts = np.array([float(t.amount) for t in txs], dtype=float)
    q1, q3 = np.percentile(amounts, [25, 75])
    iqr = q3 - q1
    iqr_upper = q3 + 1.5 * iqr
    median_amt = float(np.median(amounts))

    # Category baselines
    cat_amounts: Dict[str, List[float]] = {}
    for t in txs:
        key = t.category_id or "none"
        cat_amounts.setdefault(key, []).append(float(t.amount))
    cat_means = {k: float(np.mean(v)) for k, v in cat_amounts.items()}

    # Isolation Forest features: [log1p(amount), day_of_week, hour]
    features = np.array(
        [
            [np.log1p(float(t.amount)), float(t.transaction_date.weekday()), float(t.transaction_date.hour)]
            for t in txs
        ]
    )
    iso = IsolationForest(contamination=0.08, random_state=2026)
    iso_preds = iso.fit_predict(features)
    iso_scores = -iso.decision_function(features)  # higher = more anomalous

    existing_tx_ids = {
        r.transaction_id
        for r in db.query(AnomalyRecord).filter(AnomalyRecord.user_id == user_id).all()
    }

    # Check potential duplicate expense same amount & merchant within 24h
    seen_pairs: Dict[tuple, datetime] = {}

    for idx, tx in enumerate(txs):
        amt = float(tx.amount)
        reasons = []
        methods = []

        if amt > iqr_upper and amt > median_amt * 2.0:
            reasons.append(f"Amount ({amt:.2f} {currency}) exceeds IQR upper fence ({iqr_upper:.2f})")
            methods.append("iqr")

        cat_mean = cat_means.get(tx.category_id or "none", amt)
        if len(cat_amounts.get(tx.category_id or "none", [])) >= 3 and amt > cat_mean * 2.8:
            reasons.append(f"Category spend spike ({amt:.2f} vs category average {cat_mean:.2f})")
            methods.append("category_spike_rule")

        if iso_preds[idx] == -1 and iso_scores[idx] > 0.03 and amt > median_amt * 1.5:
            reasons.append("Multivariate outlier detected by Isolation Forest")
            methods.append("isolation_forest")

        pair_key = ((tx.merchant or tx.description[:24]).lower(), round(amt, 2))
        prev_dt = seen_pairs.get(pair_key)
        if prev_dt and abs((tx.transaction_date - prev_dt).total_seconds()) <= 86400:
            reasons.append("Potential duplicate charge with matching merchant and amount within 24 hours")
            methods.append("duplicate_rule")
        seen_pairs[pair_key] = tx.transaction_date

        if reasons and tx.id not in existing_tx_ids:
            score = round(float(max(iso_scores[idx], 0.5 if "iqr" in methods else 0.35)), 4)
            rec = AnomalyRecord(
                user_id=user_id,
                transaction_id=tx.id,
                anomaly_score=score,
                detection_method="+".join(methods),
                reason="; ".join(reasons),
                review_status="flagged",
            )
            db.add(rec)
            create_notification_once(
                db,
                user_id=user_id,
                notification_type="anomaly_alert",
                title="Unusual Transaction Detected",
                message=f"{tx.description} ({amt:.2f} {currency}) flagged: {reasons[0]}",
                dedup_key=f"anomaly:{tx.id}",
            )

    db.commit()
    return (
        db.query(AnomalyRecord)
        .filter(AnomalyRecord.user_id == user_id)
        .order_by(AnomalyRecord.detected_at.desc())
        .all()
    )
