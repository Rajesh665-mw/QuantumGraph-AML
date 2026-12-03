from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.deps import ctx_dep
from app.core.utils import clean
from app.explainability.explain import explain_transaction, global_importance
from app.models.features import build_features
from app.quantum import qml
from app.schemas.api import DatasetSwitchRequest, MLTrainRequest, QuantumRunRequest, RegenerateRequest, ReportRequest, SubnetworkQuantumRequest, TargetQuantumRequest
from app.services import reports
from app.services.context import manager
from app.services.ml_service import ml_service
from app.services.quantum_service import quantum_service

ml_router = APIRouter(prefix="/api/ml", tags=["ml"])
q_router = APIRouter(prefix="/api/quantum", tags=["quantum"])
cmp_router = APIRouter(prefix="/api/models", tags=["models"])
ex_router = APIRouter(prefix="/api/explainability", tags=["explainability"])
rep_router = APIRouter(prefix="/api/reports", tags=["reports"])
ds_router = APIRouter(prefix="/api", tags=["dataset"])


@ml_router.post("/train")
def train(req: MLTrainRequest, ctx=Depends(ctx_dep)):
    return clean(ml_service.train(ctx, req.seed, req.test_fraction))


@ml_router.get("/results")
def ml_results(ctx=Depends(ctx_dep)):
    return clean(ml_service.results) if ml_service.load_cached(ctx) else dict(trained=False, message="Models not trained yet. Run training from the Machine Learning Lab.")


@q_router.post("/run")
def quantum_run(req: QuantumRunRequest, ctx=Depends(ctx_dep)):
    return clean(quantum_service.start(ctx, req.model_dump()))


@q_router.post("/cancel")
def quantum_cancel(ctx=Depends(ctx_dep)):
    return clean(quantum_service.cancel(ctx))


@q_router.get("/results")
def quantum_results(ctx=Depends(ctx_dep)):
    return clean(quantum_service.snapshot(ctx))


@q_router.get("/history")
def quantum_history(ctx=Depends(ctx_dep)):
    return clean(quantum_service.snapshot(ctx)["history"])


@q_router.get("/history/{run_id}")
def quantum_history_item(run_id: str, ctx=Depends(ctx_dep)):
    item = quantum_service.get_history_item(run_id, ctx)
    if not item:
        raise HTTPException(404, f"Quantum experiment {run_id} not found")
    return clean(item)


@q_router.get("/export")
def quantum_export(format: str = "json", run_id: str | None = None, ctx=Depends(ctx_dep)):
    res = quantum_service.get_history_item(run_id, ctx) if run_id else quantum_service.snapshot(ctx).get("result")
    if not res:
        raise HTTPException(404, "No quantum experiment results available to export.")
    exp_id = res.get("experiment_id") or res.get("run_id") or "quantum_experiment"
    if format == "json":
        return Response(content=__import__("json").dumps(clean(res), indent=2), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{exp_id}.json"'})
    if format == "md":
        return Response(content=reports.quantum_to_markdown(res), media_type="text/markdown",
                        headers={"Content-Disposition": f'attachment; filename="{exp_id}.md"'})
    if format == "pdf":
        try:
            return Response(content=reports.quantum_to_pdf(res), media_type="application/pdf",
                            headers={"Content-Disposition": f'attachment; filename="{exp_id}.pdf"'})
        except ImportError:
            raise HTTPException(501, "PDF export needs reportlab (pip install reportlab). Use format=md or json instead.")
    raise HTTPException(422, "format must be pdf, md or json")


@q_router.post("/subnetwork")
def quantum_subnetwork(req: SubnetworkQuantumRequest, ctx=Depends(ctx_dep)):
    df = ctx.df
    accts = set(req.account_ids)
    tx_ids = set(req.transaction_ids)
    if accts:
        sub = df[df.sender_account.isin(accts) | df.receiver_account.isin(accts)]
    elif tx_ids:
        sub = df[df.transaction_id.isin(tx_ids)]
        accts = set(sub.sender_account) | set(sub.receiver_account)
    else:
        top_accts = list(ctx.risk.account_score.sort_values(ascending=False).head(12).index)
        accts = set(top_accts)
        sub = df[df.sender_account.isin(accts) | df.receiver_account.isin(accts)]
    if sub.empty:
        raise HTTPException(404, "No transactions found for the selected subnetwork.")

    # Compute node-level features requested for the selected subnetwork
    node_stats = []
    deg_counts = sub.groupby("sender_account")["receiver_account"].nunique().to_dict()
    in_deg = sub.groupby("receiver_account")["sender_account"].nunique().to_dict()
    for a in sorted(accts):
        if a not in ctx.acc.index:
            continue
        row = ctx.acc.loc[a]
        node_stats.append(dict(
            account_id=a,
            tx_count=int(row.tx_count),
            total_amount_usd=round(float(row.total_in + row.total_out), 2),
            in_amount_usd=round(float(row.total_in), 2),
            out_amount_usd=round(float(row.total_out), 2),
            network_degree=int(deg_counts.get(a, 0) + in_deg.get(a, 0)),
            counterparties=int(row.unique_counterparties),
            velocity=round(float(row.velocity), 3),
            pattern_count=len(ctx.risk.pat_by_acct.get(a, [])),
            risk_score=float(ctx.risk.account_score.get(a, 0)),
        ))
    node_stats.sort(key=lambda d: -d["risk_score"])
    X_sub, y_sub = build_features(sub.sort_values("timestamp", kind="stable"))
    return clean(qml.run_subnetwork_analysis(sub, node_stats, X_sub, y_sub, req.n_qubits, req.feature_map, False, req.seed))


@q_router.post("/compare-target")
def quantum_compare_target(req: TargetQuantumRequest, ctx=Depends(ctx_dep)):
    ml_service.load_cached(ctx)
    fs = ml_service.feature_sets(ctx)
    X_all = fs.Xtr if req.target_type == "transaction" and req.target_id in fs.Xtr.index else fs.Xte

    if req.target_type == "transaction":
        if req.target_id not in ctx.pos.index:
            raise HTTPException(404, f"Transaction {req.target_id} not found")
        tx_ids = [req.target_id]
        row = ctx.df.iloc[int(ctx.pos[req.target_id])]
        rule = ctx.risk.txn_detail(req.target_id, int(ctx.pos[req.target_id]))
        rule_summary = dict(score=rule["risk_score"], level=rule["risk_level"], status="Suspicious" if row.is_suspicious else "Normal")
    else:
        if req.target_id not in ctx.acc.index:
            raise HTTPException(404, f"Account {req.target_id} not found")
        mine = ctx.df[(ctx.df.sender_account == req.target_id) | (ctx.df.receiver_account == req.target_id)]
        tx_ids = mine.sort_values("risk_score", ascending=False).head(4)["transaction_id"].tolist()
        det = ctx.risk.account_detail(req.target_id)
        rule_summary = dict(score=det["risk_score"], level=det["risk_level"])

    if not tx_ids:
        raise HTTPException(404, f"No transactions available for {req.target_type} {req.target_id}")

    X_combined = fs.Xtr.combine_first(fs.Xte)
    X_target = X_combined.loc[[t for t in tx_ids if t in X_combined.index]]
    if X_target.empty:
        raise HTTPException(404, "Target features unavailable")

    q_cmp = qml.compare_target_with_quantum(fs.Xtr, fs.ytr, X_target, req.n_qubits, req.feature_map, req.seed)
    classical_official = {tx_id: ml_service.prediction_for(tx_id) for tx_id in X_target.index}
    return clean(dict(
        target=dict(type=req.target_type, id=req.target_id),
        rule_based=rule_summary,
        classical_ml=classical_official,
        quantum_comparison=q_cmp,
    ))


@cmp_router.get("/comparison")
def comparison(ctx=Depends(ctx_dep)):
    ml_ok = ml_service.load_cached(ctx)
    q = quantum_service.snapshot(ctx)
    classical = ml_service.results if ml_ok else None
    qr = q["result"] if q["status"] == "finished" else None
    return clean(dict(
        classical=dict(available=ml_ok, split=classical["split"] if classical else None, models=classical["models"] if classical else [], best_model=classical["best_model"] if classical else None),
        quantum=dict(status=q["status"], available=q["availability"]["available"], reason=q["availability"]["reason"] if not q["availability"]["available"] else q.get("error"),
                     data=qr["data"] if qr else None, models=qr["models"] if qr else [], best_model=qr["best_model"] if qr else None, simulator=qr["simulator"] if qr else None),
        is_synthetic=ctx.stats["is_synthetic"],
        caveat="Classical models are scored on the full chronological test set. Quantum/hybrid models run on a small enriched subsample (see baselines scored on the same subsample), so the two tables are not directly comparable."))


@ex_router.get("/global/importance")
def importance(ctx=Depends(ctx_dep)):
    ml_service.load_cached(ctx)
    return global_importance(ctx, ml_service)


@ex_router.get("/account/{account_id}")
def explain_account(account_id: str, ctx=Depends(ctx_dep)):
    if account_id not in ctx.acc.index:
        raise HTTPException(404, f"Account {account_id} not found")
    d = ctx.risk.account_detail(account_id)
    a = ctx.acc.loc[account_id]
    return clean(dict(**d, behaviour=dict(tx_count=int(a.tx_count), velocity_per_day=float(a.velocity), max_burst_1h=int(a.max_burst_1h), pass_through=float(a.pass_through),
                                          unique_counterparties=int(a.unique_counterparties), pagerank=float(a.pagerank))))


@ex_router.get("/{transaction_id}")
def explain_tx(transaction_id: str, ctx=Depends(ctx_dep)):
    ml_service.load_cached(ctx)
    out = explain_transaction(ctx, ml_service, transaction_id)
    if out is None:
        raise HTTPException(404, f"Transaction {transaction_id} not found")
    return out


@rep_router.post("/generate")
def gen_report(req: ReportRequest, ctx=Depends(ctx_dep)):
    ml_service.load_cached(ctx)
    r = reports.generate_report(ctx, ml_service, req.target_type, req.target_id.strip())
    if r is None:
        raise HTTPException(404, f"{req.target_type} {req.target_id} not found")
    return r


@rep_router.get("")
def list_reports():
    return reports.list_reports()


@rep_router.get("/{report_id}")
def get_report(report_id: str):
    r = reports.load_report(report_id)
    if not r:
        raise HTTPException(404, "Report not found")
    return r


@rep_router.get("/{report_id}/download")
def download(report_id: str, format: str = "pdf"):
    r = reports.load_report(report_id)
    if not r:
        raise HTTPException(404, "Report not found")
    if format == "json":
        return Response(content=__import__("json").dumps(r, indent=2), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{report_id}.json"'})
    if format == "md":
        return Response(content=reports.to_markdown(r), media_type="text/markdown", headers={"Content-Disposition": f'attachment; filename="{report_id}.md"'})
    if format == "pdf":
        try:
            return Response(content=reports.to_pdf(r), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{report_id}.pdf"'})
        except ImportError:
            raise HTTPException(501, "PDF export needs reportlab (pip install reportlab). Use format=md or json instead.")
    raise HTTPException(422, "format must be pdf, md or json")


@ds_router.get("/health")
def health():
    return dict(status="ok")


@ds_router.get("/dataset/info")
def dataset_info(ctx=Depends(ctx_dep)):
    from app.core.config import settings
    from app.quantum import qml
    ibm_exists = settings.resolve(settings.ibm_aml_path).exists()
    gt_pats = ctx.provider.get_ground_truth_patterns() if hasattr(ctx.provider, "get_ground_truth_patterns") and not ctx.stats["is_synthetic"] else []
    return clean(dict(
        **ctx.stats,
        configured_mode=settings.dataset_mode,
        dataset_path=str(manager.provider.path) if hasattr(manager.provider, "path") else None,
        supported_modes=["synthetic", "ibm_aml"],
        ibm_available=ibm_exists,
        can_regenerate=ctx.stats["is_synthetic"],
        ml_trained=ml_service.load_cached(ctx),
        quantum=qml.availability(),
        patterns_detected=len(ctx.patterns),
        ibm_ground_truth_patterns=len(gt_pats),
    ))


@ds_router.post("/dataset/switch")
def switch_dataset(req: DatasetSwitchRequest):
    from app.core.config import settings
    from app.data.providers import build_provider

    if req.mode == "ibm_aml" and not settings.resolve(settings.ibm_aml_path).exists():
        raise HTTPException(404, f"IBM AML dataset not found at {settings.resolve(settings.ibm_aml_path)}")
    prov = build_provider(
        req.mode,
        sample_size=req.sample_size,
        sampling_strategy=req.sampling_strategy,
        neg_pos_ratio=req.neg_pos_ratio,
        seed=req.seed,
    )
    ml_service.reset()
    quantum_service.reset()
    manager.set_provider(prov)
    ctx = manager.get()
    if not ml_service.load_cached(ctx):
        ml_service.train(ctx, settings.random_seed)
    return dataset_info(ctx)


@ds_router.get("/dataset/ibm/patterns")
def ibm_ground_truth_patterns(ctx=Depends(ctx_dep)):
    if ctx.stats["is_synthetic"]:
        return dict(available=False, patterns=[])
    pats = ctx.provider.get_ground_truth_patterns()
    return clean(dict(available=True, count=len(pats), patterns=pats[:100]))


@ds_router.post("/dataset/regenerate")
def regenerate(req: RegenerateRequest):
    prov = manager.provider
    if not getattr(prov, "is_synthetic", False):
        raise HTTPException(400, "Only the synthetic dataset can be regenerated.")
    prov.regenerate(req.seed, req.n_transactions, req.n_accounts)
    ml_service.reset(); quantum_service.reset(); manager.reset()
    return dataset_info(manager.get())
