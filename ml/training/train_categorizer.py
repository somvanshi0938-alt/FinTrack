"""Reproducible expense categorization training pipeline with validation model selection."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from ml.datasets.generate_dataset import generate_sample_bank_csv, generate_synthetic_transactions
from ml.preprocessing.text import normalize_transaction_text


def train_and_evaluate() -> dict:
    datasets_dir = ROOT_DIR / "ml" / "datasets"
    artifacts_dir = ROOT_DIR / "ml" / "artifacts"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    dataset_path = datasets_dir / "synthetic_transactions_in.csv"
    df = generate_synthetic_transactions(samples_per_category=220, seed=2026)
    df.to_csv(dataset_path, index=False)
    generate_sample_bank_csv(datasets_dir / "sample_indian_bank_statement.csv")

    df["clean_text"] = [
        normalize_transaction_text(desc, merch)
        for desc, merch in zip(df["description"], df["merchant"])
    ]

    X = df["clean_text"].values
    y = df["category"].values

    # Strict 70 / 15 / 15 stratified split (train / validation / held-out test)
    X_train, X_temp, y_train, y_temp = train_test_split(
        X, y, test_size=0.30, random_state=2026, stratify=y
    )
    X_val, X_test, y_val, y_test = train_test_split(
        X_temp, y_temp, test_size=0.50, random_state=2026, stratify=y_temp
    )

    candidates = {
        "tfidf_logistic_regression": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
                ("clf", LogisticRegression(max_iter=1000, random_state=2026)),
            ]
        ),
        "tfidf_multinomial_nb": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
                ("clf", MultinomialNB(alpha=0.3)),
            ]
        ),
    }

    val_scores = {}
    best_name = None
    best_val_f1 = -1.0
    best_pipeline = None

    for name, pipe in candidates.items():
        pipe.fit(X_train, y_train)
        val_preds = pipe.predict(X_val)
        val_f1 = float(f1_score(y_val, val_preds, average="macro"))
        val_acc = float(accuracy_score(y_val, val_preds))
        val_scores[name] = {"val_accuracy": round(val_acc, 4), "val_f1_macro": round(val_f1, 4)}
        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_name = name
            best_pipeline = pipe

    # Evaluate selected champion on completely isolated test split
    test_preds = best_pipeline.predict(X_test)
    labels = sorted(list(np.unique(y)))
    cm = confusion_matrix(y_test, test_preds, labels=labels)
    report = classification_report(y_test, test_preds, output_dict=True, zero_division=0)

    metrics = {
        "model_version": "categorizer-v1.0.0",
        "selected_algorithm": best_name,
        "dataset_name": "synthetic_transactions_in.csv",
        "dataset_rows": int(len(df)),
        "splits": {"train": int(len(X_train)), "validation": int(len(X_val)), "test": int(len(X_test))},
        "validation_comparison": val_scores,
        "test_accuracy": round(float(accuracy_score(y_test, test_preds)), 4),
        "test_precision_macro": round(float(precision_score(y_test, test_preds, average="macro", zero_division=0)), 4),
        "test_recall_macro": round(float(recall_score(y_test, test_preds, average="macro", zero_division=0)), 4),
        "test_f1_macro": round(float(f1_score(y_test, test_preds, average="macro", zero_division=0)), 4),
        "labels": labels,
        "confusion_matrix": cm.tolist(),
        "per_class_f1": {lbl: round(float(report[lbl]["f1-score"]), 4) for lbl in labels if lbl in report},
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }

    model_path = artifacts_dir / "categorizer_v1.joblib"
    metrics_path = artifacts_dir / "categorizer_metrics.json"
    joblib.dump(best_pipeline, model_path)
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    print(f"Trained {best_name} | Test Accuracy={metrics['test_accuracy']} | Macro F1={metrics['test_f1_macro']}")
    return metrics


if __name__ == "__main__":
    train_and_evaluate()
