"""QuantumGraph AML - FastAPI entry point.  Run:  uvicorn app.main:app --reload --port 8000  (from backend/)"""
from __future__ import annotations

import os
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import accounts, analysis, dashboard, graph, lab, transactions
from app.core.config import settings
from app.services.context import manager
from app.services.ml_service import ml_service
from app.services.quantum_service import quantum_service

app = FastAPI(title="QuantumGraph AML API", version="1.0.0",
              description="Hybrid quantum-classical graph analytics for suspicious money movement on IBM AML HI-Small and benchmark networks.")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")], allow_methods=["*"], allow_headers=["*"])
for r in (dashboard.router, transactions.router, accounts.router, graph.router, analysis.patterns_router, analysis.router,
          lab.ml_router, lab.q_router, lab.cmp_router, lab.ex_router, lab.rep_router, lab.ds_router):
    app.include_router(r)
manager.listeners += [ml_service.reset, quantum_service.reset]


def _warmup():
    try:
        ctx = manager.get()
        if not ml_service.load_cached(ctx):
            ml_service.train(ctx, settings.random_seed)
    except Exception as e:  # noqa: BLE001 - routes report the real error on request
        print(f"[warmup] skipped: {type(e).__name__}: {e}")


@app.on_event("startup")
def startup():
    if not os.environ.get("QG_SKIP_WARMUP"):
        threading.Thread(target=_warmup, daemon=True).start()
