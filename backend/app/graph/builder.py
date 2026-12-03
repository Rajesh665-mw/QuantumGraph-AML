"""Graph sampling + layout. The UI never receives the whole transaction network, only bounded subgraphs."""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd

from app.core.utils import clean


def _aggregate(ctx, rows: pd.DataFrame, focus: str | None = None, roles: dict | None = None, meta: dict | None = None) -> dict:
    roles = roles or {}
    g = rows.groupby(["sender_account", "receiver_account"])
    edges = []
    pairs = set(g.groups)
    for (s, r), grp in g:
        edges.append(dict(
            id=f"{s}->{r}", source=s, target=r, count=int(len(grp)), total_amount_usd=round(float(grp.amount_usd.sum()), 2),
            suspicious_count=int(grp.is_suspicious.sum()), is_suspicious=bool(grp.is_suspicious.any()),
            transaction_ids=grp.transaction_id.head(25).tolist(), first_ts=grp.timestamp.min().isoformat(), last_ts=grp.timestamp.max().isoformat(),
            max_risk_score=round(float(grp.risk_score.max()), 1), bidirectional=(r, s) in pairs))
    node_ids = sorted({e["source"] for e in edges} | {e["target"] for e in edges} | ({focus} if focus else set()))
    deg = pd.Series(0, index=node_ids)
    for e in edges:
        deg[e["source"]] += 1; deg[e["target"]] += 1
    G = nx.Graph()
    G.add_nodes_from(node_ids)
    G.add_weighted_edges_from([(e["source"], e["target"], 1 + np.log1p(e["count"])) for e in edges])
    pos = nx.spring_layout(G, seed=7, k=2.2 / max(np.sqrt(len(node_ids)), 1), iterations=150, weight="weight") if len(node_ids) > 1 else {node_ids[0]: (0, 0)}
    spread = 200 + 55 * np.sqrt(len(node_ids))  # grow the canvas with node count so nodes do not overlap
    nodes = []
    for n in node_ids:
        a = ctx.acc.loc[n] if n in ctx.acc.index else None
        sc = float(ctx.risk.account_score.get(n, 0))
        nodes.append(dict(id=n, label=n, bank=str(a.bank) if a is not None else "UNKNOWN", risk_score=sc, risk_level=str(ctx.risk.account_level.get(n, "LOW")),
                          tx_count=int(a.tx_count) if a is not None else 0, degree=int(deg[n]), suspicious=bool(a is not None and a.suspicious_count > 0),
                          role=roles.get(n), is_focus=(n == focus), x=round(float(pos[n][0]) * spread, 1), y=round(float(pos[n][1]) * spread * 0.75, 1)))
    return clean(dict(nodes=nodes, edges=edges, meta=dict(node_count=len(nodes), edge_count=len(edges), **(meta or {}))))


def _filter_rows(sub: pd.DataFrame, risk_level: str | None = None, min_amount: float | None = None,
                 max_amount: float | None = None, date_from: str | None = None, date_to: str | None = None) -> pd.DataFrame:
    if risk_level:
        levels = [x.strip().upper() for x in risk_level.split(",") if x.strip()]
        if levels:
            sub = sub[sub.risk_level.isin(levels)]
    if min_amount is not None:
        sub = sub[sub.amount_usd >= min_amount]
    if max_amount is not None:
        sub = sub[sub.amount_usd <= max_amount]
    if date_from:
        sub = sub[sub.timestamp >= pd.Timestamp(date_from)]
    if date_to:
        sub = sub[sub.timestamp < pd.Timestamp(date_to) + pd.Timedelta(days=1)]
    return sub


def _prioritise(sub: pd.DataFrame, include_normal: bool, max_edges: int,
                risk_level: str | None = None, min_amount: float | None = None,
                max_amount: float | None = None, date_from: str | None = None, date_to: str | None = None) -> tuple[pd.DataFrame, bool]:
    sub = _filter_rows(sub, risk_level, min_amount, max_amount, date_from, date_to)
    if not include_normal:
        sub = sub[(sub.is_suspicious == 1) | (sub.risk_score >= 50)]
    total = len(sub)
    sub = sub.assign(_p=sub.is_suspicious * 1e9 + sub.risk_score * 1e5 + sub.amount_usd.clip(upper=9e4)).sort_values("_p", ascending=False)
    return sub.head(max_edges), total > max_edges


def overview(ctx, top_n: int = 12, include_normal: bool = True, max_edges: int = 300,
             risk_level: str | None = None, min_amount: float | None = None,
             max_amount: float | None = None, date_from: str | None = None, date_to: str | None = None) -> dict:
    seeds = set(ctx.risk.account_score.sort_values(ascending=False).head(top_n).index)
    sub = ctx.df[ctx.df.sender_account.isin(seeds) | ctx.df.receiver_account.isin(seeds)]
    sub, trunc = _prioritise(sub, include_normal, max_edges, risk_level, min_amount, max_amount, date_from, date_to)
    return _aggregate(ctx, sub, meta=dict(view="overview", truncated=trunc, description=f"Top {top_n} highest-risk accounts and their transactions (sampled, max {max_edges} transactions)."))


def neighborhood(ctx, account: str, depth: int = 1, include_normal: bool = True, max_edges: int = 300,
                 risk_level: str | None = None, min_amount: float | None = None,
                 max_amount: float | None = None, date_from: str | None = None, date_to: str | None = None) -> dict:
    df = ctx.df
    sub = df[(df.sender_account == account) | (df.receiver_account == account)]
    if depth >= 2:
        nbrs = pd.concat([sub.sender_account, sub.receiver_account]).drop_duplicates()
        nbrs = [n for n in nbrs if n != account]
        nbrs = sorted(nbrs, key=lambda n: -float(ctx.risk.account_score.get(n, 0)))[:8]
        sub = pd.concat([sub, df[df.sender_account.isin(nbrs) | df.receiver_account.isin(nbrs)]]).drop_duplicates("transaction_id")
    sub, trunc = _prioritise(sub, include_normal, max_edges, risk_level, min_amount, max_amount, date_from, date_to)
    return _aggregate(ctx, sub, focus=account, meta=dict(view="account", account=account, depth=depth, truncated=trunc,
                                                          description=f"{depth}-hop neighbourhood of {account} (sampled, max {max_edges} transactions)."))


def pattern_graph(ctx, pattern: dict, context: bool = False) -> dict:
    sub = ctx.df[ctx.df.transaction_id.isin(pattern["transactions"])]
    if context:
        hub = pattern["accounts"][0]
        extra = ctx.df[((ctx.df.sender_account == hub) | (ctx.df.receiver_account == hub)) & ~ctx.df.transaction_id.isin(pattern["transactions"])]
        sub = pd.concat([sub, _prioritise(extra, True, 40)[0]])
    return _aggregate(ctx, sub, roles=pattern["details"].get("roles", {}),
                      meta=dict(view="pattern", pattern_id=pattern["pattern_id"], pattern_type=pattern["pattern_type"], risk_score=pattern["risk_score"],
                                explanation=pattern["explanation"], truncated=False, description=pattern["explanation"]))
