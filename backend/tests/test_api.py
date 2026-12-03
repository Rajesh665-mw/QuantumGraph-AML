def test_health_and_dataset_info(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    info = client.get("/api/dataset/info").json()
    assert info["mode"] == "synthetic" and info["is_synthetic"] and info["warning"]


def test_dashboard(client):
    o = client.get("/api/dashboard/overview").json()
    k = o["kpis"]
    assert k["total_transactions"] == 4000 and k["suspicious_transactions"] > 0 and 0 < k["suspicious_rate"] < 1
    assert k["total_volume_usd"] > 0 and k["suspicious_accounts"] > 0 and k["high_risk_transactions"] >= 0
    assert len(o["top_suspicious_accounts"]) == 8 and len(o["recent_suspicious"]) == 10
    assert all("explanation" in item and "detected_pattern" in item for item in o["recent_suspicious"])
    c = client.get("/api/dashboard/transactions").json()
    assert c["time_series"] and c["amount_distribution"] and c["payment_methods"] and c["currencies"]
    assert sum(r["total"] for r in c["time_series"]) == 4000


def test_transaction_filtering_sorting_pagination(client):
    r = client.get("/api/transactions", params=dict(page_size=10, suspicious="true", sort_by="amount_usd", sort_dir="desc")).json()
    amts = [t["amount_usd"] for t in r["items"]]
    assert len(r["items"]) == 10 and amts == sorted(amts, reverse=True) and all(t["is_suspicious"] == 1 for t in r["items"])
    assert r["total_pages"] == -(-r["total"] // 10)
    one = r["items"][0]
    by_id = client.get("/api/transactions", params=dict(q=one["transaction_id"])).json()
    assert by_id["total"] == 1
    by_acct = client.get("/api/transactions", params=dict(account=one["sender_account"], page_size=100)).json()
    assert all(one["sender_account"] in (t["sender_account"], t["receiver_account"]) for t in by_acct["items"])
    m = client.get("/api/transactions", params=dict(payment_method="Wire", min_amount=10000, page_size=50)).json()
    assert all(t["payment_method"] == "Wire" and t["amount_usd"] >= 10000 for t in m["items"])
    d = client.get("/api/transactions", params=dict(date_from="2026-01-05", date_to="2026-01-06", page_size=200)).json()
    assert all("2026-01-05" <= t["timestamp"][:10] <= "2026-01-06" for t in d["items"])
    assert client.get("/api/transactions", params=dict(sort_by="bogus")).status_code == 422
    assert client.get("/api/transactions", params=dict(date_from="nope")).status_code == 422


def test_not_found(client):
    assert client.get("/api/transactions/NOPE").status_code == 404
    assert client.get("/api/accounts/NOPE").status_code == 404
    assert client.get("/api/graph/account/NOPE").status_code == 404
    assert client.get("/api/patterns/NOPE").status_code == 404
    assert client.get("/api/reports/INV-nope").status_code == 404


def test_account_intelligence(client):
    top = client.get("/api/accounts", params=dict(page_size=3)).json()["items"]
    assert [a["risk_score"] for a in top] == sorted([a["risk_score"] for a in top], reverse=True)
    p = client.get(f"/api/accounts/{top[0]['account_id']}").json()
    assert p["tx_count"] == p["in_count"] + p["out_count"] and p["risk"]["components"] and p["counterparties"]
    t = client.get(f"/api/accounts/{top[0]['account_id']}/transactions", params=dict(direction="out")).json()
    assert all(x["sender_account"] == top[0]["account_id"] for x in t["items"])


def test_graph_is_bounded_and_well_formed(client):
    g = client.get("/api/graph", params=dict(max_edges=60)).json()
    ids = {n["id"] for n in g["nodes"]}
    assert 0 < len(g["edges"]) <= 60 and all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    assert all({"x", "y", "risk_level", "degree"} <= set(n) for n in g["nodes"])
    for view in ["fan_in", "fan_out", "layering", "circular"]:
        pg = client.get("/api/graph", params=dict(view=view)).json()
        assert pg["nodes"] and pg["patterns"] and pg["meta"]["pattern_type"] == view
    fg = client.get("/api/graph", params=dict(include_normal="false", risk_level="HIGH,CRITICAL", min_amount=100)).json()
    assert all(e["is_suspicious"] or e["max_risk_score"] >= 50 for e in fg["edges"])
    assert client.get("/api/graph", params=dict(view="bogus")).status_code == 422
    assert client.get("/api/graph", params=dict(date_from="bad-date")).status_code == 422


def test_patterns_and_analysis(client):
    s = client.get("/api/patterns/summary").json()
    assert s["types"] and s["ground_truth_check"]["recall"] > 0.8
    pid = client.get("/api/patterns", params=dict(page_size=1)).json()["items"][0]["pattern_id"]
    assert client.get(f"/api/patterns/{pid}").json()["transactions"]
    a = client.get("/api/analysis/summary").json()
    assert sum(l["accounts"] for l in a["levels"]) == 350


def test_explainability(client):
    tx = client.get("/api/transactions", params=dict(suspicious="true", sort_by="risk_score", page_size=1)).json()["items"][0]["transaction_id"]
    e = client.get(f"/api/explainability/{tx}").json()
    assert e["reasons"] and e["risk"]["components"] and all("text" in r for r in e["reasons"])
    g = client.get("/api/explainability/global/importance").json()
    assert g["risk_components"]


def test_ml_train_and_comparison(client):
    assert client.post("/api/ml/train", json={}).status_code == 200
    r = client.get("/api/ml/results").json()
    assert r["trained"] and len(r["models"]) == 3
    for m in r["models"]:
        assert {"precision", "recall", "f1", "roc_auc", "pr_auc", "fpr", "confusion", "train_seconds"} <= set(m["metrics"])
    sp = r["split"]
    assert sp["train_size"] + sp["test_size"] == 4000
    cmp_ = client.get("/api/models/comparison").json()
    assert cmp_["classical"]["available"] and cmp_["caveat"]
    tx = client.get("/api/transactions", params=dict(page_size=1)).json()["items"][0]["transaction_id"]
    assert client.get(f"/api/explainability/{tx}").json()["ml_prediction"]["models"]


def test_reports(client):
    acct = client.get("/api/accounts", params=dict(page_size=1)).json()["items"][0]["account_id"]
    rep = client.post("/api/reports/generate", json=dict(target_type="account", target_id=acct)).json()
    rid = rep["investigation_id"]
    assert rid.startswith("INV-") and rep["dataset"]["is_synthetic"]
    for fmt, ctype in [("pdf", "application/pdf"), ("md", "text/markdown"), ("json", "application/json")]:
        r = client.get(f"/api/reports/{rid}/download", params=dict(format=fmt))
        assert r.status_code == 200 and ctype in r.headers["content-type"]
    assert client.get(f"/api/reports/{rid}/download").content[:4] == b"%PDF"
    assert any(x["investigation_id"] == rid for x in client.get("/api/reports").json())
    assert client.post("/api/reports/generate", json=dict(target_type="account", target_id="NOPE")).status_code == 404


def test_dataset_switch_and_reset(client, monkeypatch, tmp_path):
    from app.core.config import settings
    from app.services.context import manager
    orig_provider = manager.provider
    lines = ["Timestamp,From Bank,Account,To Bank,Account,Amount Received,Receiving Currency,Amount Paid,Payment Currency,Payment Format,Is Laundering"]
    for i in range(60):
        lbl = 1 if i < 12 else 0
        lines.append(f"2022/09/0{1 + i // 24} {i % 24:02d}:00,010,A{i % 10},020,B{(i + 3) % 10},2500.0,US Dollar,2500.0,US Dollar,Wire,{lbl}")
    csv_path = tmp_path / "HI-Small_Trans.csv"
    csv_path.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setattr(settings, "ibm_aml_path", str(csv_path))
    monkeypatch.setattr(settings, "ibm_accounts_path", str(tmp_path / "missing_acc.csv"))
    monkeypatch.setattr(settings, "ibm_patterns_path", str(tmp_path / "missing_pat.txt"))

    try:
        sw = client.post("/api/dataset/switch", json=dict(mode="ibm_aml", sample_size=2000, sampling_strategy="positive_preserving", seed=42))
        assert sw.status_code == 200
        info = sw.json()
        assert info["mode"] == "ibm_aml" and info["is_synthetic"] is False and info["n_transactions"] == 60
        assert info["validation_report"]["duplicate_columns_detected"] == ["Account"]
    finally:
        manager.set_provider(orig_provider)
        manager.get()
