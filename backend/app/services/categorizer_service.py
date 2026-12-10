"""ML-powered automatic expense categorization with deterministic rule fallback."""

import json
from pathlib import Path
import re
import sys
from typing import Optional

import joblib
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.metrics import ML_INFERENCE_DURATION
from app.models.intelligence import CategorizationModelVersion

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.preprocessing.text import normalize_transaction_text  # noqa: E402


RULE_KEYWORDS = {
    "Food and Dining": ["swiggy", "zomato", "blinkit", "zepto", "dmart", "restaurant", "cafe", "coffee", "grocery", "dining"],
    "Shopping": ["amazon", "flipkart", "myntra", "nykaa", "croma", "mall", "store", "shopping"],
    "Transportation": ["uber", "ola", "irctc", "metro", "petrol", "fuel", "hpcl", "indigo", "fastag", "cab", "flight"],
    "Rent": ["rent", "nobroker", "landlord", "hostel", "pg", "lease", "maintenance"],
    "Utilities": ["bescom", "electricity", "power", "gas", "water", "airtel", "jiofiber", "broadband", "wifi", "recharge"],
    "Entertainment": ["bookmyshow", "pvr", "movie", "cinema", "concert", "gaming", "playstation"],
    "Healthcare": ["apollo", "1mg", "practo", "pharmeasy", "pharmacy", "medicine", "hospital", "clinic", "lab"],
    "Education": ["udemy", "coursera", "book", "tuition", "college", "university", "exam", "course"],
    "Salary": ["salary", "payroll", "stipend", "payout", "freelance"],
    "Investments": ["zerodha", "groww", "sip", "mutual fund", "ppf", "nps", "equity", "investment"],
    "Subscriptions": ["netflix", "spotify", "youtube premium", "prime", "subscription", "cult", "gym", "membership"],
}


class CategorizerService:
    """Loads serialized TF-IDF classifier and predicts categories safely on CPU."""

    def __init__(self) -> None:
        self._pipeline = None
        self._metrics = None

    def _artifact_dir(self) -> Path:
        settings = get_settings()
        return Path(settings.ML_ARTIFACT_DIR)

    def _load(self) -> None:
        if self._pipeline is not None:
            return
        art_dir = self._artifact_dir()
        model_file = art_dir / "categorizer_v1.joblib"
        metrics_file = art_dir / "categorizer_metrics.json"
        if model_file.exists():
            self._pipeline = joblib.load(model_file)
        if metrics_file.exists():
            self._metrics = json.loads(metrics_file.read_text(encoding="utf-8"))

    def sync_model_version(self, db: Session) -> Optional[CategorizationModelVersion]:
        """Register the trained ML model metrics into the database if not already recorded."""
        self._load()
        if not self._metrics:
            return None
        version = self._metrics.get("model_version", "categorizer-v1.0.0")
        existing = (
            db.query(CategorizationModelVersion)
            .filter(CategorizationModelVersion.version == version)
            .first()
        )
        if existing:
            return existing
        record = CategorizationModelVersion(
            version=version,
            algorithm=self._metrics.get("selected_algorithm", "tfidf_logistic_regression"),
            dataset_name=self._metrics.get("dataset_name", "synthetic_transactions_in.csv"),
            accuracy=float(self._metrics.get("test_accuracy", 0.0)),
            precision_macro=float(self._metrics.get("test_precision_macro", 0.0)),
            recall_macro=float(self._metrics.get("test_recall_macro", 0.0)),
            f1_macro=float(self._metrics.get("test_f1_macro", 0.0)),
            metrics_json=json.dumps(self._metrics),
            artifact_path=str(self._artifact_dir() / "categorizer_v1.joblib"),
            is_active=True,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    def get_metrics(self) -> dict:
        self._load()
        return self._metrics or {}

    def _rule_fallback(self, text: str) -> tuple[str, float]:
        lowered = text.lower()
        for category, words in RULE_KEYWORDS.items():
            for word in words:
                if re.search(rf"\b{re.escape(word)}\b", lowered):
                    return category, 0.72
        return "Other", 0.35

    def predict(self, description: str, merchant: Optional[str] = None) -> dict:
        """Predict expense category, returning confidence, source, and review flag."""
        settings = get_settings()
        threshold = settings.CATEGORIZER_CONFIDENCE_THRESHOLD
        self._load()

        with ML_INFERENCE_DURATION.time():
            cleaned = normalize_transaction_text(description, merchant)
            model_version = (self._metrics or {}).get("model_version", "rule-fallback-v1")

            if self._pipeline is not None:
                probs = self._pipeline.predict_proba([cleaned])[0]
                classes = self._pipeline.classes_
                best_idx = int(probs.argmax())
                pred_cat = str(classes[best_idx])
                confidence = float(probs[best_idx])

                if confidence >= threshold:
                    return {
                        "predicted_category": pred_cat,
                        "confidence": round(confidence, 4),
                        "source": "ml_model",
                        "needs_manual_review": False,
                        "model_version": model_version,
                    }

                # Low ML confidence: check deterministic rule fallback
                rule_cat, rule_conf = self._rule_fallback(f"{merchant or ''} {description}")
                if rule_cat != "Other":
                    return {
                        "predicted_category": rule_cat,
                        "confidence": round(rule_conf, 4),
                        "source": "rule_fallback",
                        "needs_manual_review": rule_conf < threshold,
                        "model_version": model_version,
                    }
                return {
                    "predicted_category": pred_cat,
                    "confidence": round(confidence, 4),
                    "source": "ml_low_confidence",
                    "needs_manual_review": True,
                    "model_version": model_version,
                }

            rule_cat, rule_conf = self._rule_fallback(f"{merchant or ''} {description}")
            return {
                "predicted_category": rule_cat,
                "confidence": round(rule_conf, 4),
                "source": "rule_fallback",
                "needs_manual_review": rule_conf < threshold,
                "model_version": "rule-fallback-v1",
            }


categorizer_service = CategorizerService()
