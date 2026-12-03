from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import ctx_dep, paginate
from app.core.config import PATTERN_CFG as C
from app.core.utils import clean
from app.analysis.risk import COMPONENTS
from app.services.ml_service import ml_service
from app.explainability.explain import explain_transaction

patterns_router = APIRouter(prefix="/api/patterns", tags=["patterns"])
router = APIRouter(prefix="/api/analysis", tags=["analysis"])


def _brief(p):
    return dict(pattern_id=p["pattern_id"], pattern_type=p["pattern_type"], risk_score=p["risk_score"], confidence=p["confidence"], explanation=p["explanation"],
                accounts=p["accounts"][:12], account_count=len(p["accounts"]), transaction_count=p["transaction_count"], total_amount_usd=p["total_amount_usd"],
                start=p["details"].get("start"), end=p["details"].get("end"))


@patterns_router.get("")
def list_patterns(type: str | None = None, min_risk: float = 0, account: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), ctx=Depends(ctx_dep)):
    ps = [p for p in ctx.patterns if (not type or p["pattern_type"] == type) and p["risk_score"] >= min_risk and (not account or account in p["accounts"])]
    return clean(dict(**paginate(len(ps), page, page_size), items=[_brief(p) for p in ps[(page - 1) * page_size: page * page_size]]))


@patterns_router.get("/summary")
def pattern_summary(ctx=Depends(ctx_dep)):
    by = {}
    for p in ctx.patterns:
        d = by.setdefault(p["pattern_type"], dict(pattern_type=p["pattern_type"], count=0, flagged=0, max_risk=0.0, transactions=set()))
        d["count"] += 1; d["flagged"] += p["risk_score"] >= C["flagged_pattern_risk"]; d["max_risk"] = max(d["max_risk"], p["risk_score"]); d["transactions"].update(p["transactions"])
    types = [dict(**{k: v for k, v in d.items() if k != "transactions"}, transactions=len(d["transactions"])) for d in by.values()]
    flagged = {t for p in ctx.patterns if p["risk_score"] >= C["flagged_pattern_risk"] for t in p["transactions"]}
    gt = None
    if ctx.stats["is_synthetic"]:
        lab = set(ctx.df.loc[ctx.df.is_suspicious == 1, "transaction_id"])
        gt = dict(labelled_suspicious=len(lab), flagged_transactions=len(flagged), recall=len(flagged & lab) / max(len(lab), 1), precision=len(flagged & lab) / max(len(flagged), 1),
                  note="Compared with the generator's own labels - indicates the detectors work as designed on synthetic data, not real-world accuracy.")
    return clean(dict(types=sorted(types, key=lambda d: -d["max_risk"]), total=len(ctx.patterns), flagged_threshold=C["flagged_pattern_risk"], ground_truth_check=gt))


@patterns_router.get("/{pattern_id}")
def pattern_detail(pattern_id: str, ctx=Depends(ctx_dep)):
    p = ctx.pattern_by_id.get(pattern_id)
    if not p:
        raise HTTPException(404, f"Pattern {pattern_id} not found")
    return clean({**_brief(p), "accounts": p["accounts"], "transactions": p["transactions"], "details": p["details"]})


@router.get("/summary")
def summary(ctx=Depends(ctx_dep)):
    r = ctx.risk
    hist = [dict(bucket=f"{lo}-{lo + 9}", accounts=int(((r.account_score >= lo) & (r.account_score < lo + 10 + (1 if lo == 90 else 0))).sum())) for lo in range(0, 100, 10)]
    return clean(dict(levels=[dict(level=l, accounts=int((r.account_level == l).sum())) for l in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]], score_histogram=hist,
                      components=[dict(key=k, label=lab, strength=s, accounts_active=int((r.components[k] >= 0.4).sum())) for k, (lab, s) in COMPONENTS.items()],
                      method="Rule-based noisy-OR combination of computed features and detected patterns. Not a trained model."))


@router.get("/risk/{account_id}")
def account_risk(account_id: str, ctx=Depends(ctx_dep)):
    if account_id not in ctx.acc.index:
        raise HTTPException(404, f"Account {account_id} not found")
    return clean(ctx.risk.account_detail(account_id))


@router.get("/transaction/{transaction_id}")
def transaction_risk(transaction_id: str, ctx=Depends(ctx_dep)):
    if transaction_id not in ctx.pos.index:
        raise HTTPException(404, f"Transaction {transaction_id} not found")
    return clean(ctx.risk.txn_detail(transaction_id, int(ctx.pos[transaction_id])))
