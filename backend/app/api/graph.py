from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import ctx_dep
from app.graph.builder import neighborhood, overview, pattern_graph

router = APIRouter(prefix="/api/graph", tags=["graph"])
VIEWS = ["overview", "fan_in", "fan_out", "layering", "circular", "rapid_movement", "burst", "structuring"]


@router.get("")
def graph(view: str = Query("overview"), pattern_id: str | None = None, top_n: int = Query(12, ge=3, le=60), max_edges: int = Query(220, ge=20, le=600),
          include_normal: bool = True, context: bool = False, risk_level: str | None = None, min_amount: float | None = None,
          max_amount: float | None = None, date_from: str | None = None, date_to: str | None = None, ctx=Depends(ctx_dep)):
    if view not in VIEWS:
        raise HTTPException(422, f"view must be one of {VIEWS}")
    if view == "overview":
        try:
            return overview(ctx, top_n, include_normal, max_edges, risk_level, min_amount, max_amount, date_from, date_to)
        except ValueError:
            raise HTTPException(422, "date_from/date_to must be YYYY-MM-DD")
    avail = [p for p in ctx.patterns if p["pattern_type"] == view]
    listing = [dict(pattern_id=p["pattern_id"], risk_score=p["risk_score"], accounts=len(p["accounts"]), transactions=p["transaction_count"], hub=p["accounts"][0]) for p in avail[:40]]
    if not avail:
        return dict(nodes=[], edges=[], meta=dict(view="pattern", pattern_type=view, node_count=0, edge_count=0, truncated=False, description=f"No {view} patterns detected."), patterns=[])
    chosen = ctx.pattern_by_id.get(pattern_id) if pattern_id else avail[0]
    if chosen is None or chosen["pattern_type"] != view:
        raise HTTPException(404, f"Pattern {pattern_id} not found for view {view}")
    g = pattern_graph(ctx, chosen, context)
    g["patterns"] = listing
    return g


@router.get("/account/{account_id}")
def account_graph(account_id: str, depth: int = Query(1, ge=1, le=2), include_normal: bool = True, max_edges: int = Query(220, ge=20, le=600),
                  risk_level: str | None = None, min_amount: float | None = None, max_amount: float | None = None,
                  date_from: str | None = None, date_to: str | None = None, ctx=Depends(ctx_dep)):
    if account_id not in ctx.acc.index:
        raise HTTPException(404, f"Account {account_id} not found")
    try:
        return neighborhood(ctx, account_id, depth, include_normal, max_edges, risk_level, min_amount, max_amount, date_from, date_to)
    except ValueError:
        raise HTTPException(422, "date_from/date_to must be YYYY-MM-DD")
