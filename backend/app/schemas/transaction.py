"""Standardised transaction schema. Every data provider must emit this shape."""
from __future__ import annotations

import pandas as pd

from app.core.config import FX_TO_USD

REQUIRED_COLUMNS = [
    "transaction_id", "timestamp", "sender_account", "receiver_account",
    "amount", "currency", "payment_method", "is_suspicious",
]
OPTIONAL_DEFAULTS = {"sender_bank": "UNKNOWN", "receiver_bank": "UNKNOWN"}
STANDARD_COLUMNS = REQUIRED_COLUMNS + list(OPTIONAL_DEFAULTS) + ["amount_usd"]


def normalize_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """Validate + coerce a provider's output into the standard schema.

    Adds ``amount_usd`` (indicative FX) so cross-currency totals are meaningful.
    Extra provider-specific columns (e.g. ``injected_pattern``) are preserved but
    never used as model features.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Provider output is missing required columns: {missing}")
    out = df.copy()
    for col, default in OPTIONAL_DEFAULTS.items():
        if col not in out.columns:
            out[col] = default
    out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
    out["amount"] = pd.to_numeric(out["amount"], errors="coerce")
    out = out.dropna(subset=["timestamp", "amount", "sender_account", "receiver_account"])
    for col in ["transaction_id", "sender_account", "receiver_account", "currency",
                "payment_method", "sender_bank", "receiver_bank"]:
        out[col] = out[col].astype(str)
    out["is_suspicious"] = pd.to_numeric(out["is_suspicious"], errors="coerce").fillna(0).clip(0, 1).astype(int)
    out["amount_usd"] = out["amount"] * out["currency"].map(FX_TO_USD).fillna(1.0)
    out = out.drop_duplicates("transaction_id").sort_values("timestamp", kind="stable").reset_index(drop=True)
    extras = [c for c in out.columns if c not in STANDARD_COLUMNS]
    return out[STANDARD_COLUMNS + extras]
