"""Investigation reports: JSON (source of truth) + Markdown + PDF (reportlab)."""
from __future__ import annotations

import io
import json
import math
import uuid
from datetime import datetime

from app.core.config import settings
from app.core.utils import clean
from app.explainability.explain import explain_transaction
from app.graph.builder import neighborhood, pattern_graph


def _dir():
    d = settings.artifacts_path / "reports"
    d.mkdir(parents=True, exist_ok=True)
    return d


def generate_report(ctx, ml, target_type: str, target_id: str) -> dict | None:
    now = datetime.now()
    rid = f"INV-{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4].upper()}"
    if target_type == "account":
        if target_id not in ctx.acc.index:
            return None
        det = ctx.risk.account_detail(target_id)
        acc = ctx.acc.loc[target_id]
        txs = ctx.df[(ctx.df.sender_account == target_id) | (ctx.df.receiver_account == target_id)]
        cp = {}
        for _, t in txs.iterrows():
            o = t.receiver_account if t.sender_account == target_id else t.sender_account
            d = cp.setdefault(o, dict(account_id=o, tx_count=0, volume_usd=0.0))
            d["tx_count"] += 1; d["volume_usd"] += float(t.amount_usd)
        related = sorted(({**v, "risk_score": float(ctx.risk.account_score.get(k, 0)), "risk_level": str(ctx.risk.account_level.get(k, "LOW"))} for k, v in cp.items()),
                         key=lambda d: (-d["risk_score"], -d["volume_usd"]))[:12]
        summary = dict(bank=acc.bank, total_transactions=int(acc.tx_count), incoming=int(acc.in_count), outgoing=int(acc.out_count),
                       received_usd=float(acc.total_in), sent_usd=float(acc.total_out), unique_counterparties=int(acc.unique_counterparties),
                       labelled_suspicious=int(acc.suspicious_count))
        recent = [dict(transaction_id=t.transaction_id, timestamp=t.timestamp, sender=t.sender_account, receiver=t.receiver_account,
                       amount_usd=float(t.amount_usd), risk_score=float(t.risk_score)) for t in txs.sort_values("risk_score", ascending=False).head(10).itertuples()]
        report = dict(risk=dict(score=det["risk_score"], level=det["risk_level"], components=det["components"][:6]), patterns=det["patterns"],
                      explanation=[r["text"] for r in det["reasons"]], summary=summary, related_accounts=related, key_transactions=recent,
                      graph=neighborhood(ctx, target_id, 1, True, 40), ml_prediction=None)
    else:
        ex = explain_transaction(ctx, ml, target_id)
        if ex is None:
            return None
        accts = {ex["sender"]["account_id"], ex["receiver"]["account_id"]}
        for p in ex["patterns"][:1]:
            accts |= set(ctx.pattern_by_id[p["pattern_id"]]["accounts"])
        related = [dict(account_id=a, risk_score=float(ctx.risk.account_score[a]), risk_level=str(ctx.risk.account_level[a])) for a in sorted(accts)][:15]
        pat = ctx.pattern_by_id[ex["patterns"][0]["pattern_id"]] if ex["patterns"] else None
        report = dict(risk=dict(score=ex["risk"]["risk_score"], level=ex["risk"]["risk_level"], components=ex["risk"]["components"]), patterns=ex["patterns"],
                      explanation=[r["text"] for r in ex["reasons"]] + [ex["graph_explanation"]], summary=ex["transaction"], related_accounts=related,
                      key_transactions=[], ml_prediction=ex["ml_prediction"],
                      graph=pattern_graph(ctx, pat) if pat else neighborhood(ctx, ex["sender"]["account_id"], 1, True, 30))
    report.update(
        investigation_id=rid,
        generated_at=now.isoformat(timespec="seconds"),
        target=dict(type=target_type, id=target_id),
        dataset=dict(
            mode=ctx.stats["mode"],
            label=ctx.stats["label"],
            is_synthetic=ctx.stats["is_synthetic"],
            warning=ctx.stats["warning"],
            n_transactions=ctx.stats["n_transactions"],
            n_suspicious=ctx.stats["n_suspicious"],
            prevalence=ctx.stats.get("prevalence"),
            sampling_report=ctx.stats.get("sampling_report"),
        ),
    )
    report = clean(report)
    (_dir() / f"{rid}.json").write_text(json.dumps(report))
    return report


def list_reports() -> list[dict]:
    out = []
    for p in sorted(_dir().glob("INV-*.json"), reverse=True):
        r = json.loads(p.read_text())
        out.append(dict(investigation_id=r["investigation_id"], generated_at=r["generated_at"], target=r["target"], risk=dict(score=r["risk"]["score"], level=r["risk"]["level"])))
    return out


def load_report(rid: str) -> dict | None:
    p = _dir() / f"{rid}.json"
    return json.loads(p.read_text()) if p.exists() and rid.startswith("INV-") and "/" not in rid else None


def to_markdown(r: dict) -> str:
    ds = r["dataset"]
    L = [f"# Investigation {r['investigation_id']}", f"*Generated {r['generated_at']}* - target: **{r['target']['type']} {r['target']['id']}**", ""]
    L += [f"*Dataset:* **{ds['label']}** (`{ds.get('mode', 'synthetic')}`) · Transactions: {ds.get('n_transactions', '-')} · Positives: {ds.get('n_suspicious', '-')}"]
    if ds.get("sampling_report"):
        sr = ds["sampling_report"]
        L += [f"*Sampling:* `{sr['strategy']}` (seed={sr['seed']}, sample prevalence={sr['sample_prevalence']:.4%}, original prevalence={sr['original_prevalence']:.4%})"]
    if ds["is_synthetic"]:
        L += [f"> **{ds['label']}** - {ds['warning']}", ""]
    L += [f"## Risk: {r['risk']['score']:.0f}/100 ({r['risk']['level']})", ""]
    L += [f"- {c['label']}: {c['contribution']:.1f}" for c in r["risk"]["components"] if c["contribution"] > 0]
    L += ["", "## Suspicious patterns"] + ([f"- **{p['pattern_type']}** ({p['pattern_id']}, risk {p['risk_score']:.0f}): {p['explanation']}" for p in r["patterns"]] or ["- none detected"])
    L += ["", "## Explanation"] + [f"- {t}" for t in r["explanation"]]
    L += ["", "## Summary"] + [f"- {k}: {v}" for k, v in r["summary"].items()]
    L += ["", "## Related accounts"] + [f"- {a['account_id']} (risk {a['risk_score']:.0f}, {a['risk_level']})" for a in r["related_accounts"]]
    if r.get("ml_prediction"):
        L += ["", f"## ML prediction (split: {r['ml_prediction']['split']})"] + [f"- {m['name']}: p={m['probability']:.3f} -> {'suspicious' if m['predicted_suspicious'] else 'normal'}" for m in r["ml_prediction"]["models"]]
    return "\n".join(L)


def to_pdf(r: dict) -> bytes:
    from reportlab.graphics.shapes import Circle, Drawing, Line, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=r["investigation_id"])
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    S = [Paragraph(f"Investigation Report {r['investigation_id']}", st["Title"]),
         Paragraph(f"Generated {r['generated_at']} &nbsp;|&nbsp; Target: {r['target']['type']} <b>{esc(r['target']['id'])}</b>", st["Normal"])]
    if r["dataset"]["is_synthetic"]:
        S += [Spacer(1, 4), Paragraph(f"<font color='#b45309'><b>{esc(r['dataset']['label'])}</b> - {esc(r['dataset']['warning'])}</font>", st["Normal"])]
    S += [Spacer(1, 8), Paragraph(f"Risk score: {r['risk']['score']:.0f}/100 - {r['risk']['level']}", st["Heading2"])]
    comp = [["Risk component", "Contribution"]] + [[c["label"], f"{c['contribution']:.1f}"] for c in r["risk"]["components"] if c["contribution"] > 0]
    t = Table(comp, colWidths=[110 * mm, 30 * mm]); t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), .3, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    S += [t, Paragraph("Suspicious patterns detected", st["Heading2"])]
    S += [Paragraph(f"&bull; <b>{esc(p['pattern_type'])}</b> ({esc(p['pattern_id'])}, risk {p['risk_score']:.0f}): {esc(p['explanation'])}", st["BodyText"]) for p in r["patterns"]] or [Paragraph("None detected.", st["BodyText"])]
    S += [Paragraph("Explanation", st["Heading2"])] + [Paragraph(f"&bull; {esc(x)}", st["BodyText"]) for x in r["explanation"]]
    S += [Paragraph("Summary", st["Heading2"]), Table([[k, esc(v)] for k, v in r["summary"].items()], colWidths=[50 * mm, 100 * mm], style=TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), .25, colors.lightgrey)]))]
    S += [Paragraph("Related accounts", st["Heading2"]), Paragraph(", ".join(f"{esc(a['account_id'])} ({a['risk_score']:.0f})" for a in r["related_accounts"]) or "-", st["BodyText"])]
    if r.get("ml_prediction"):
        S += [Paragraph(f"ML prediction (split: {r['ml_prediction']['split']})", st["Heading2"])] + [Paragraph(f"&bull; {esc(m['name'])}: p={m['probability']:.3f} - {'suspicious' if m['predicted_suspicious'] else 'normal'}" , st["BodyText"]) for m in r["ml_prediction"]["models"]]
    nodes, edges = r["graph"]["nodes"][:24], r["graph"]["edges"]
    if nodes:
        W = H = 170 * mm
        d = Drawing(W, H); cx = cy = W / 2; rad = W / 2 - 18 * mm
        pos = {n["id"]: (cx + rad * math.cos(2 * math.pi * i / len(nodes)), cy + rad * math.sin(2 * math.pi * i / len(nodes))) for i, n in enumerate(nodes)}
        for e in edges:
            if e["source"] in pos and e["target"] in pos:
                (x1, y1), (x2, y2) = pos[e["source"]], pos[e["target"]]
                d.add(Line(x1, y1, x2, y2, strokeColor=colors.HexColor("#ef4444" if e["is_suspicious"] else "#94a3b8"), strokeWidth=1.4 if e["is_suspicious"] else .5))
        col = {"CRITICAL": "#ef4444", "HIGH": "#f97316", "MEDIUM": "#eab308", "LOW": "#22c55e"}
        for n in nodes:
            x, y = pos[n["id"]]
            d.add(Circle(x, y, 5, fillColor=colors.HexColor(col[n["risk_level"]]), strokeColor=colors.white))
            d.add(String(x + 6, y + 3, n["id"], fontSize=6))
        S += [Paragraph("Network graph (sampled)", st["Heading2"]), d]
    doc.build(S)
    return buf.getvalue()


def quantum_to_markdown(r: dict) -> str:
    c = r["config"]
    exp_id = r.get("experiment_id") or r.get("run_id") or "QEXP"
    lines = [
        f"# QuantumGraph AML — Quantum Experiment Report ({exp_id})",
        f"*Execution Mode:* **LOCAL QUANTUM SIMULATION** | *Simulator:* {r.get('simulator', '-')}",
        f"*Dataset:* **{r.get('dataset_label', '-')}** ({r.get('dataset_size', '-')} total transactions) | *Finished:* {r.get('finished_at', '-')}",
        "",
        "## Configuration",
        f"- Qubits: {c['n_qubits']} | Top selected features: {c.get('top_k_features', 12)} | Feature map: {c['feature_map'].upper()} (reps={c['fm_reps']})",
        f"- Optimizer: {c.get('optimizer', 'cobyla').upper()} | Shots: {c.get('shots', 256)} | VQC enabled: {c['run_vqc']} (maxiter={c.get('vqc_maxiter', '-')})",
        f"- Train subset: {r['data']['train_samples']} ({r['data']['train_positive']} suspicious) | Test subset: {r['data']['test_samples']} ({r['data']['test_positive']} suspicious)",
        f"- PCA variance kept: {r['data']['pca_explained_variance']:.1%} | Runtime: {r.get('runtime_seconds', '-')}s",
        "",
        "## Classical vs Quantum Comparison (Same Subsample)",
        "| Model | Track | Precision | Recall | F1 | PR-AUC | ROC-AUC | Accuracy | Train (s) | Predict (s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in r.get("models", []):
        x = m["metrics"]
        roc = f"{x['roc_auc']:.3f}" if x.get("roc_auc") is not None else "-"
        pr = f"{x['pr_auc']:.3f}" if x.get("pr_auc") is not None else "-"
        acc = f"{x['accuracy']:.3f}" if x.get("accuracy") is not None else "-"
        lines.append(
            f"| {m['name']} | {m['track']} | {x['precision']:.3f} | {x['recall']:.3f} | {x['f1']:.3f} | "
            f"{pr} | {roc} | {acc} | {x.get('train_seconds', '-')} | {x.get('predict_seconds', '-')} |"
        )
    if r.get("dimensionality_reduction_note"):
        lines += ["", "## Dimensionality Reduction", f"- {r['dimensionality_reduction_note']}"]
    lines += [
        "",
        "## Limitations & Honest Interpretation",
        f"- {r.get('disclaimer', 'Local CPU quantum simulation on a bounded subsample; no quantum advantage claimed.')}",
    ]
    return "\n".join(lines)


def quantum_to_pdf(r: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st = getSampleStyleSheet()
    buf = io.BytesIO()
    exp_id = r.get("experiment_id") or r.get("run_id") or "QEXP"
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=15 * mm, bottomMargin=15 * mm, title=exp_id)
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    c = r["config"]

    S = [
        Paragraph(f"QuantumGraph AML — Experiment {esc(exp_id)}", st["Title"]),
        Paragraph(f"<b>LOCAL QUANTUM SIMULATION</b> &nbsp;|&nbsp; {esc(r.get('simulator', '-'))}", st["Normal"]),
        Paragraph(f"Dataset: <b>{esc(r.get('dataset_label', '-'))}</b> ({r.get('dataset_size', '-')} txns) &nbsp;|&nbsp; Finished: {esc(r.get('finished_at', '-'))} &nbsp;|&nbsp; Runtime: {r.get('runtime_seconds', '-')}s", st["Normal"]),
        Spacer(1, 6),
        Paragraph("Experiment Configuration", st["Heading2"]),
        Table(
            [
                ["Qubits", str(c["n_qubits"]), "Top Features", str(c.get("top_k_features", 12))],
                ["Feature Map", f"{c['feature_map'].upper()} (reps={c['fm_reps']})", "Optimizer", c.get("optimizer", "cobyla").upper()],
                ["Train Samples", f"{r['data']['train_samples']} ({r['data']['train_positive']} pos)", "Test Samples", f"{r['data']['test_samples']} ({r['data']['test_positive']} pos)"],
                ["PCA Variance", f"{r['data']['pca_explained_variance']:.1%}", "Circuit Depth", str(r.get("circuit", {}).get("depth", "-"))],
            ],
            colWidths=[32 * mm, 52 * mm, 32 * mm, 52 * mm],
            style=TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey)]),
        ),
        Spacer(1, 6),
        Paragraph("Classical vs Quantum Model Comparison (Same Subsample)", st["Heading2"]),
    ]

    rows = [["Model", "Prec", "Rec", "F1", "PR-AUC", "ROC-AUC", "Acc", "Train(s)"]]
    for m in r.get("models", []):
        x = m["metrics"]
        rows.append([
            esc(m["name"]),
            f"{x['precision']:.3f}",
            f"{x['recall']:.3f}",
            f"{x['f1']:.3f}",
            f"{x['pr_auc']:.3f}" if x.get("pr_auc") is not None else "-",
            f"{x['roc_auc']:.3f}" if x.get("roc_auc") is not None else "-",
            f"{x['accuracy']:.3f}" if x.get("accuracy") is not None else "-",
            str(x.get("train_seconds", "-")),
        ])
    t = Table(rows, colWidths=[56 * mm, 16 * mm, 16 * mm, 16 * mm, 18 * mm, 18 * mm, 16 * mm, 18 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
    ]))
    S += [t, Spacer(1, 6), Paragraph("Limitations & Honest Interpretation", st["Heading2"])]
    if r.get("dimensionality_reduction_note"):
        S.append(Paragraph(f"&bull; {esc(r['dimensionality_reduction_note'])}", st["BodyText"]))
    S.append(Paragraph(f"&bull; {esc(r.get('disclaimer', 'Local quantum simulation only; no quantum advantage claimed.'))}", st["BodyText"]))
    doc.build(S)
    return buf.getvalue()
