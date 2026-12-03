from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, Query

from app.api.deps import ctx_dep, tx_records
from app.core.config import PATTERN_CFG as C
from app.core.utils import clean
from app.explainability.explain import explain_transaction
from app.services.ml_service import ml_service

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def overview(ctx=Depends(ctx_dep)):
    df, susp = ctx.df, ctx.df[ctx.df.is_suspicious == 1]
    top = ctx.risk.account_score.sort_values(ascending=False).head(8)
    recent_df = susp.sort_values("timestamp", ascending=False).head(10)
    recent = tx_records(recent_df)
    for item in recent:
        pats = sorted(ctx.risk.pat_by_txn.get(item["transaction_id"], []), key=lambda p: -p["risk_score"])
        item["detected_pattern"] = pats[0]["pattern_type"] if pats else None
        item["pattern_id"] = pats[0]["pattern_id"] if pats else None
        ex = explain_transaction(ctx, ml_service, item["transaction_id"])
        item["explanation"] = ex["reasons"][0]["text"] if ex and ex["reasons"] else (pats[0]["explanation"] if pats else "Flagged suspicious activity")
    return clean(dict(
        dataset=ctx.stats,
        kpis=dict(total_transactions=len(df), total_accounts=ctx.stats["n_accounts"], suspicious_transactions=len(susp),
                  suspicious_accounts=int((ctx.acc.suspicious_count > 0).sum()),
                  suspicious_rate=len(susp) / max(len(df), 1), suspicious_amount_usd=float(susp.amount_usd.sum()),
                  total_volume_usd=float(df.amount_usd.sum()),
                  high_risk_transactions=int((df.risk_score >= 50).sum()),
                  high_risk_accounts=int((ctx.risk.account_score >= 50).sum()), critical_accounts=int((ctx.risk.account_score >= 75).sum())),
        top_suspicious_accounts=[dict(account_id=a, risk_score=float(s), risk_level=ctx.risk.account_level[a], bank=ctx.acc.bank[a],
                                      suspicious_count=int(ctx.acc.suspicious_count[a]), tx_count=int(ctx.acc.tx_count[a])) for a, s in top.items()],
        recent_suspicious=recent))


@router.get("/transactions")
def charts(bucket: str = Query("day", pattern="^(day|hour)$"), ctx=Depends(ctx_dep)):
    df = ctx.df
    rule = "D" if bucket == "day" else "h"
    ts = df.set_index("timestamp").resample(rule).agg(total=("transaction_id", "size"), suspicious=("is_suspicious", "sum"), volume_usd=("amount_usd", "sum")).reset_index()
    series = [dict(bucket=r.timestamp.strftime("%Y-%m-%d" if bucket == "day" else "%m-%d %H:00"), total=int(r.total), suspicious=int(r.suspicious),
                   normal=int(r.total - r.suspicious), volume_usd=float(r.volume_usd)) for r in ts.itertuples()]
    edges = [0, 10, 50, 100, 500, 1_000, 5_000, 10_000, 50_000, 100_000, 500_000, np.inf]
    labels = ["<$10", "$10-50", "$50-100", "$100-500", "$500-1k", "$1k-5k", "$5k-10k", "$10k-50k", "$50k-100k", "$100k-500k", ">$500k"]
    b = pd.cut(df.amount_usd, edges, labels=labels, right=False)
    hist = df.groupby([b, "is_suspicious"], observed=False).size().unstack(fill_value=0).reindex(labels).fillna(0)
    amount_dist = [dict(range=k, normal=int(v.get(0, 0)), suspicious=int(v.get(1, 0))) for k, v in hist.iterrows()]

    def breakdown(col):
        g = df.groupby(col).agg(total=("transaction_id", "size"), suspicious=("is_suspicious", "sum"), volume_usd=("amount_usd", "sum")).sort_values("total", ascending=False)
        return [dict(name=k, total=int(r.total), suspicious=int(r.suspicious), volume_usd=float(r.volume_usd)) for k, r in g.iterrows()]

    by_pattern: dict[str, set] = {}
    for p in ctx.patterns:
        if p["risk_score"] >= C["flagged_pattern_risk"]:
            by_pattern.setdefault(p["pattern_type"], set()).update(p["transactions"])
    return clean(dict(
        bucket=bucket, time_series=series, amount_distribution=amount_dist, payment_methods=breakdown("payment_method"), currencies=breakdown("currency"),
        suspicious_by_pattern=sorted([dict(name=k, transactions=len(v)) for k, v in by_pattern.items()], key=lambda d: -d["transactions"]),
        risk_levels=[dict(name=l, transactions=int((df.risk_level == l).sum()), accounts=int((ctx.risk.account_level == l).sum())) for l in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]]))
