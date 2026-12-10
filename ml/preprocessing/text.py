"""Shared text normalization for FinTrackK expense categorization."""

import re


NOISE_TOKENS_RE = re.compile(
    r"\b(upi|imps|neft|rtgs|pos|ecom|txn|ref|utr|id|via|pay|to|from|inr|rs)\b",
    re.IGNORECASE,
)
DIGITS_RE = re.compile(r"\b\d+\b")
NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
WHITESPACE_RE = re.compile(r"\s+")


def normalize_transaction_text(description: str, merchant: str | None = None) -> str:
    """Normalize merchant + description text for TF-IDF vectorization."""
    parts = [merchant or "", description or ""]
    combined = " ".join(p.strip() for p in parts if p and p.strip()).lower()
    combined = NON_ALNUM_RE.sub(" ", combined)
    combined = DIGITS_RE.sub(" ", combined)
    combined = NOISE_TOKENS_RE.sub(" ", combined)
    combined = WHITESPACE_RE.sub(" ", combined).strip()
    return combined or "unknown transaction"
