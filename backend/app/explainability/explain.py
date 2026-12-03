"""Explanations are generated only from computed features, rules and detected patterns - never free-text 'AI'."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.analysis.risk import COMPONENTS
from app.core.config import PATTERN_CFG as C, risk_level
from app.core.utils import clean

PATTERN_NAMES = {"fan_in": "fan-in", "fan_out": "fan-out", "layering": "layering chain", "circular": "circular flow",
                 "rapid_movement": "rapid movement", "burst": "transaction burst", "structuring": "structuring"}


def _pct(series: pd.Series, value: float) -> float:
    return float((series <= value).mean())


def explain_transaction(ctx, ml, tx_id: str) -> dict | None:
    if tx_id not in ctx.pos.index:
        return None
    pos = int(ctx.pos[tx_id])
    row = ctx.df.iloc[pos]
    s, r = row.sender_account, row.receiver_account
    sa, ra = ctx.acc.loc[s], ctx.acc.loc[r]
    reasons = []
    pats = sorted(ctx.risk.pat_by_txn.get(tx_id, []), key=lambda p: -p["risk_score"])
    for p in pats:
        reasons.append(dict(source=f"pattern:{p['pattern_type']}", severity=p["risk_score"], text=f"Part of a detected {PATTERN_NAMES[p['pattern_type']]} pattern: {p['explanation']}", pattern_id=p["pattern_id"]))
    if _pct(ctx.acc.out_count, sa.out_count) >= 0.95 and sa.out_count >= 10:
        reasons.append(dict(source="feature:sender_activity", severity=55, text=f"Sender {s} has unusually high outgoing activity ({int(sa.out_count)} transfers, top {max(1, round(100 * (1 - _pct(ctx.acc.out_count, sa.out_count))))}% of accounts)."))
    if _pct(ctx.acc.unique_receivers, sa.unique_receivers) >= 0.95 and sa.unique_receivers >= 10:
        reasons.append(dict(source="feature:sender_receivers", severity=50, text=f"Funds were transferred to {int(sa.unique_receivers)} distinct accounts by this sender."))
    prior = ctx.df[(ctx.df.receiver_account == s) & (ctx.df.timestamp <= row.timestamp) & (ctx.df.transaction_id != tx_id)]
    if len(prior):
        last = prior.iloc[-1]
        mins = (row.timestamp - last.timestamp).total_seconds() / 60
        if mins <= C["rapid_window_hours"] * 60 and last.amount_usd >= C["rapid_min_amount_usd"]:
            reasons.append(dict(source="feature:timing", severity=60, text=f"Transaction occurred {mins:.0f} minutes after the sender received ${last.amount_usd:,.0f}."))
    thr, band = C["structuring_threshold_usd"], C["structuring_band"]
    if thr * (1 - band) <= row.amount_usd < thr:
        reasons.append(dict(source="feature:threshold", severity=45, text=f"Amount ${row.amount_usd:,.0f} sits just below the ${thr:,.0f} reporting threshold."))
    med = ctx.df.loc[ctx.df.sender_account == s, "amount_usd"].median()
    if med > 0 and row.amount_usd / med >= 10 and row.amount_usd >= 5000:
        reasons.append(dict(source="feature:amount", severity=40, text=f"Amount is {row.amount_usd / med:.0f}x the sender's median transfer (${med:,.0f})."))
    if ra.pass_through > 0.8 and min(ra.in_count, ra.out_count) >= 3:
        reasons.append(dict(source="feature:receiver_pass_through", severity=45, text=f"Receiver {r} forwards {ra.pass_through:.0%} of what it receives - intermediary behaviour."))
    for acct, label in [(s, "Sender"), (r, "Receiver")]:
        sc = float(ctx.risk.account_score[acct])
        if sc >= 50:
            reasons.append(dict(source="network:account_risk", severity=sc * 0.6, text=f"{label} {acct} has a {risk_level(sc)} account risk score ({sc:.0f}/100)."))
    cps = pd.concat([ctx.df.loc[ctx.df.sender_account == s, "receiver_account"], ctx.df.loc[ctx.df.receiver_account == s, "sender_account"],
                     ctx.df.loc[ctx.df.sender_account == r, "receiver_account"], ctx.df.loc[ctx.df.receiver_account == r, "sender_account"]]).drop_duplicates()
    n_high = int((ctx.risk.account_score.reindex(cps).fillna(0) >= 50).sum())
    if n_high >= 2:
        reasons.append(dict(source="network:neighbours", severity=40, text=f"The sender and receiver are connected to {n_high} other high-risk accounts."))
    reasons = sorted(reasons, key=lambda d: -d["severity"])[:8]
    graph_text = (" ".join(f"This transfer is one of {p['transaction_count']} transactions forming a {PATTERN_NAMES[p['pattern_type']]} involving {len(p['accounts'])} accounts." for p in pats[:2])
                  or "No multi-account suspicious pattern includes this transaction.")
    return clean(dict(
        transaction=dict(transaction_id=tx_id, timestamp=row.timestamp, sender_account=s, receiver_account=r, amount=row.amount, currency=row.currency,
                         amount_usd=row.amount_usd, payment_method=row.payment_method, is_suspicious=int(row.is_suspicious)),
        risk=ctx.risk.txn_detail(tx_id, pos), reasons=reasons, graph_explanation=graph_text,
        patterns=[dict(pattern_id=p["pattern_id"], pattern_type=p["pattern_type"], risk_score=p["risk_score"], confidence=p["confidence"], explanation=p["explanation"]) for p in pats],
        sender=dict(account_id=s, risk_score=float(ctx.risk.account_score[s]), risk_level=ctx.risk.account_level[s]),
        receiver=dict(account_id=r, risk_score=float(ctx.risk.account_score[r]), risk_level=ctx.risk.account_level[r]),
        ml_prediction=ml.prediction_for(tx_id) if ml.results else None,
        ml_contributions=ml.lr_contributions(tx_id) if ml.results else [],
        note="Reasons are produced by rules over computed features and detected patterns. ML contributions are logistic-regression coefficient x standardised feature value."))


def global_importance(ctx, ml) -> dict:
    flagged = ctx.risk.account_score >= 50
    comp = ctx.risk.components
    rows = [dict(key=k, label=lab, strength=s, mean_value_all=round(float(comp[k].mean()), 4),
                 mean_value_flagged=round(float(comp.loc[flagged, k].mean()) if flagged.any() else 0.0, 4),
                 accounts_active=int((comp[k] >= 0.4).sum())) for k, (lab, s) in COMPONENTS.items()]
    return clean(dict(risk_components=sorted(rows, key=lambda d: -d["mean_value_flagged"] * d["strength"]),
                      ml=[dict(key=m["key"], name=m["name"], importance=m["importance"]) for m in (ml.results or {}).get("models", [])],
                      ml_trained=bool(ml.results)))
