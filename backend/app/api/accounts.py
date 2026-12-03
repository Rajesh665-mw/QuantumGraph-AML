from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import ctx_dep, paginate, tx_records
from app.core.utils import clean
from app.schemas.api import AccountPage

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


def acct_table(ctx) -> pd.DataFrame:
    if not hasattr(ctx, "_acct_table"):
        a = ctx.acc
        ctx._acct_table = pd.DataFrame(dict(
            account_id=a.index, bank=a.bank.to_numpy(), tx_count=a.tx_count.astype(int).to_numpy(), in_count=a.in_count.astype(int).to_numpy(),
            out_count=a.out_count.astype(int).to_numpy(), total_in_usd=a.total_in.round(2).to_numpy(), total_out_usd=a.total_out.round(2).to_numpy(),
            unique_counterparties=a.unique_counterparties.astype(int).to_numpy(), suspicious_count=a.suspicious_count.astype(int).to_numpy(),
            risk_score=ctx.risk.account_score.reindex(a.index).to_numpy(), risk_level=ctx.risk.account_level.reindex(a.index).to_numpy()))
    return ctx._acct_table


@router.get("", response_model=AccountPage)
def list_accounts(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200), q: str | None = None, risk_level: str | None = None,
                  bank: str | None = None, sort_by: str = "risk_score", sort_dir: str = Query("desc", pattern="^(asc|desc)$"), ctx=Depends(ctx_dep)):
    t = acct_table(ctx)
    if q:
        t = t[t.account_id.str.lower().str.contains(q.strip().lower(), regex=False)]
    if risk_level:
        t = t[t.risk_level.isin([x.upper() for x in risk_level.split(",")])]
    if bank:
        t = t[t.bank == bank]
    if sort_by not in t.columns:
        raise HTTPException(422, f"sort_by must be one of {list(t.columns)}")
    t = t.sort_values(sort_by, ascending=sort_dir == "asc", kind="stable")
    return dict(**paginate(len(t), page, page_size), items=clean(t.iloc[(page - 1) * page_size: page * page_size].to_dict("records")))


@router.get("/banks")
def banks(ctx=Depends(ctx_dep)):
    return sorted(acct_table(ctx).bank.unique())


@router.get("/{account_id}")
def account_profile(account_id: str, ctx=Depends(ctx_dep)):
    if account_id not in ctx.acc.index:
        raise HTTPException(404, f"Account {account_id} not found")
    a, df = ctx.acc.loc[account_id], ctx.df
    mine = df[(df.sender_account == account_id) | (df.receiver_account == account_id)]
    out_ = mine[mine.sender_account == account_id].groupby("receiver_account").agg(sent_usd=("amount_usd", "sum"), sent_count=("transaction_id", "size"))
    in_ = mine[mine.receiver_account == account_id].groupby("sender_account").agg(received_usd=("amount_usd", "sum"), received_count=("transaction_id", "size"))
    cp = out_.join(in_, how="outer").fillna(0)
    cp["tx_count"] = cp.sent_count + cp.received_count
    cp["risk_score"] = ctx.risk.account_score.reindex(cp.index).fillna(0)
    cp["risk_level"] = ctx.risk.account_level.reindex(cp.index).fillna("LOW")
    cp = cp.sort_values(["risk_score", "tx_count"], ascending=False).head(20).reset_index().rename(columns={"index": "account_id"})
    cp = cp.rename(columns={cp.columns[0]: "account_id"})
    daily = mine.set_index("timestamp").resample("D").agg(count=("transaction_id", "size"), suspicious=("is_suspicious", "sum")).reset_index()
    detail = ctx.risk.account_detail(account_id)
    return clean(dict(
        account_id=account_id, bank=a.bank, tx_count=int(a.tx_count), in_count=int(a.in_count), out_count=int(a.out_count), total_in_usd=float(a.total_in),
        total_out_usd=float(a.total_out), unique_counterparties=int(a.unique_counterparties), suspicious_count=int(a.suspicious_count),
        first_seen=a.first_seen, last_seen=a.last_seen, risk_score=detail["risk_score"], risk_level=detail["risk_level"], risk=detail,
        counterparties=cp.to_dict("records"), activity=[dict(day=r.timestamp.strftime("%Y-%m-%d"), count=int(r.count), suspicious=int(r.suspicious)) for r in daily.itertuples()]))


@router.get("/{account_id}/transactions")
def account_transactions(account_id: str, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                         direction: str = Query("all", pattern="^(all|in|out)$"), ctx=Depends(ctx_dep)):
    if account_id not in ctx.acc.index:
        raise HTTPException(404, f"Account {account_id} not found")
    df = ctx.df
    m = {"all": (df.sender_account == account_id) | (df.receiver_account == account_id), "in": df.receiver_account == account_id, "out": df.sender_account == account_id}[direction]
    sub = df[m].sort_values("timestamp", ascending=False)
    return dict(**paginate(len(sub), page, page_size), items=tx_records(sub.iloc[(page - 1) * page_size: page * page_size]))
