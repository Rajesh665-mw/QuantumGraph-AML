from __future__ import annotations

import math

import pandas as pd
from fastapi import HTTPException

from app.core.utils import clean
from app.services.context import AnalysisContext, manager


def ctx_dep() -> AnalysisContext:
    try:
        return manager.get()
    except FileNotFoundError as e:
        raise HTTPException(503, f"Dataset unavailable: {e}")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"Data layer error: {type(e).__name__}: {e}")


def paginate(total: int, page: int, page_size: int) -> dict:
    return dict(page=page, page_size=page_size, total=int(total), total_pages=max(1, math.ceil(total / page_size)))


def tx_records(df: pd.DataFrame) -> list[dict]:
    cols = ["transaction_id", "timestamp", "sender_account", "receiver_account", "amount", "currency", "amount_usd", "payment_method",
            "is_suspicious", "risk_score", "risk_level", "sender_bank", "receiver_bank"]
    recs = df[cols].to_dict("records")
    for r in recs:
        r["timestamp"] = pd.Timestamp(r["timestamp"]).isoformat()
        r["status"] = "Suspicious" if r["is_suspicious"] else "Normal"
    return clean(recs)
