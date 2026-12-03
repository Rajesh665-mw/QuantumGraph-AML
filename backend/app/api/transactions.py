from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import ctx_dep, paginate, tx_records
from app.explainability.explain import explain_transaction
from app.schemas.api import TransactionPage
from app.services.ml_service import ml_service

router = APIRouter(prefix="/api/transactions", tags=["transactions"])
SORTS = {"timestamp", "amount_usd", "risk_score", "transaction_id", "sender_account", "receiver_account", "payment_method", "currency"}


@router.get("", response_model=TransactionPage)
def list_transactions(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200), q: str | None = None, account: str | None = None,
                      suspicious: str = Query("all", pattern="^(all|true|false)$"), risk_level: str | None = None, min_amount: float | None = None,
                      max_amount: float | None = None, payment_method: str | None = None, currency: str | None = None, date_from: str | None = None,
                      date_to: str | None = None, sort_by: str = "timestamp", sort_dir: str = Query("desc", pattern="^(asc|desc)$"), ctx=Depends(ctx_dep)):
    df = ctx.df
    m = pd.Series(True, index=df.index)
    if q:
        ql = q.strip().lower()
        m &= (df.transaction_id.str.lower().str.contains(ql, regex=False) | df.sender_account.str.lower().str.contains(ql, regex=False)
              | df.receiver_account.str.lower().str.contains(ql, regex=False))
    if account:
        m &= (df.sender_account == account) | (df.receiver_account == account)
    if suspicious != "all":
        m &= df.is_suspicious == (1 if suspicious == "true" else 0)
    if risk_level:
        m &= df.risk_level.isin([x.upper() for x in risk_level.split(",")])
    if min_amount is not None:
        m &= df.amount_usd >= min_amount
    if max_amount is not None:
        m &= df.amount_usd <= max_amount
    if payment_method:
        m &= df.payment_method == payment_method
    if currency:
        m &= df.currency == currency
    try:
        if date_from:
            m &= df.timestamp >= pd.Timestamp(date_from)
        if date_to:
            m &= df.timestamp < pd.Timestamp(date_to) + pd.Timedelta(days=1)
    except ValueError:
        raise HTTPException(422, "date_from/date_to must be YYYY-MM-DD")
    if sort_by not in SORTS:
        raise HTTPException(422, f"sort_by must be one of {sorted(SORTS)}")
    sub = df[m].sort_values(sort_by, ascending=sort_dir == "asc", kind="stable")
    total = len(sub)
    page_df = sub.iloc[(page - 1) * page_size: page * page_size]
    return dict(**paginate(total, page, page_size), items=tx_records(page_df))


@router.get("/filters")
def filters(ctx=Depends(ctx_dep)):
    df = ctx.df
    return dict(payment_methods=sorted(df.payment_method.unique()), currencies=sorted(df.currency.unique()), risk_levels=["LOW", "MEDIUM", "HIGH", "CRITICAL"],
                date_min=df.timestamp.min().date().isoformat(), date_max=df.timestamp.max().date().isoformat(),
                amount_min=float(df.amount_usd.min()), amount_max=float(df.amount_usd.max()))


@router.get("/{transaction_id}")
def transaction_detail(transaction_id: str, ctx=Depends(ctx_dep)):
    ml_service.load_cached(ctx)
    out = explain_transaction(ctx, ml_service, transaction_id)
    if out is None:
        raise HTTPException(404, f"Transaction {transaction_id} not found")
    row = ctx.df.iloc[int(ctx.pos[transaction_id])]
    out["transaction"].update(sender_bank=row.sender_bank, receiver_bank=row.receiver_bank, status="Suspicious" if row.is_suspicious else "Normal")
    return out
