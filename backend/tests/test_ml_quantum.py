import time

from app.models.features import FEATURE_NAMES
from app.models.metrics import compute_metrics
from app.quantum import qml
from app.services.ml_service import FeatureSets


def test_split_is_chronological_and_leakage_free(ctx):
    fs = FeatureSets(ctx.df)
    assert fs.train_df.timestamp.max() <= fs.test_df.timestamp.min()
    assert set(fs.Xtr.index).isdisjoint(fs.Xte.index)
    assert list(fs.Xtr.columns) == FEATURE_NAMES
    assert not any("suspicious" in c or "pattern" in c or "label" in c for c in fs.Xtr.columns)


def test_metrics_confusion_and_fpr():
    m = compute_metrics([0, 0, 1, 1], [0.1, 0.6, 0.4, 0.9], 0.5)
    assert m["confusion"] == dict(tn=1, fp=1, fn=1, tp=1) and m["fpr"] == 0.5 and m["accuracy"] == 0.5 and m["pr_auc"] is not None
    single = compute_metrics([0, 0, 0], [0.1, 0.2, 0.3], 0.5)
    assert single["roc_auc"] is None and single["pr_auc"] is None


def test_quantum_unavailable_is_graceful(monkeypatch, ctx):
    from app.services.quantum_service import QuantumService
    monkeypatch.setattr(qml, "availability", lambda: dict(available=False, versions={}, missing=["qiskit"], reason="Missing Qiskit"))
    res = qml.run_experiment(None, None, None, None)
    assert res["status"] == "unavailable" and res["available"] is False
    snap = QuantumService().start(ctx, {})
    assert snap["status"] == "unavailable" and "Qiskit" in snap["error"]


def test_quantum_config_is_clamped_and_warns():
    cfg = qml.clean_config(dict(n_qubits=99, top_k_features=99, train_size=100000, vqc_maxiter=0, shots=99999, feature_map="bad", optimizer="bad"))
    assert cfg["n_qubits"] == 6 and cfg["top_k_features"] == 24 and cfg["train_size"] == 240 and cfg["vqc_maxiter"] == 5 and cfg["shots"] == 2048
    assert cfg["feature_map"] == "zz" and cfg["optimizer"] == "cobyla"
    assert qml.estimate_warnings(cfg)


def test_quantum_feature_maps_and_circuit_info():
    if not qml.availability()["available"]:
        return
    for fm_name in ("zz", "z", "angle"):
        fm = qml.build_feature_map(fm_name, 3, 1)
        info = qml.circuit_info(fm, fm_name)
        assert info["qubits"] == 3 and info["depth"] > 0 and info["measurements"] == 3 and info["gate_count"] > 0


def test_quantum_experiment_runs_all_models_honestly(ctx):
    if not qml.availability()["available"]:
        return
    fs = FeatureSets(ctx.df)
    res = qml.run_experiment(
        fs.Xtr, fs.ytr, fs.Xte, fs.yte,
        dict(n_qubits=3, top_k_features=10, train_size=40, test_size=30, feature_map="zz", run_vqc=True, vqc_maxiter=10),
    )
    assert res["status"] == "finished" and "LOCAL QUANTUM SIMULATION" in res["simulator"]
    assert "advantage" in res["disclaimer"].lower()
    keys = {m["key"] for m in res["models"]}
    assert {
        "classical_lr_reduced",
        "classical_rf_reduced",
        "classical_gb_reduced",
        "classical_svm_rbf",
        "quantum_kernel_svm",
        "quantum_vqc",
        "hybrid",
    } <= keys
    for m in res["models"]:
        assert 0 <= m["metrics"]["pr_auc"] <= 1
        assert 0 <= m["metrics"]["accuracy"] <= 1
        assert "predict_seconds" in m["metrics"] and "pr_curve" in m["metrics"]


def test_quantum_api_job_history_export_and_integrations(client):
    if not qml.availability()["available"]:
        return
    r = client.post("/api/quantum/run", json=dict(n_qubits=3, top_k_features=8, train_size=36, test_size=24, feature_map="angle", run_vqc=False)).json()
    assert r["status"] in ("running", "finished")
    for _ in range(120):
        s = client.get("/api/quantum/results").json()
        if s["status"] != "running":
            break
        time.sleep(0.8)
    assert s["status"] == "finished", s.get("error")
    exp_id = s["result"]["experiment_id"]
    assert exp_id.startswith("QEXP-")
    assert any(h["experiment_id"] == exp_id for h in client.get("/api/quantum/history").json())
    assert client.get(f"/api/quantum/history/{exp_id}").status_code == 200
    assert client.get("/api/models/comparison").json()["quantum"]["models"]

    for fmt, ctype in [("pdf", "application/pdf"), ("md", "text/markdown"), ("json", "application/json")]:
        exp = client.get("/api/quantum/export", params=dict(format=fmt, run_id=exp_id))
        assert exp.status_code == 200 and ctype in exp.headers["content-type"]

    # Subnetwork quantum analysis & target quantum comparison
    sub = client.post("/api/quantum/subnetwork", json=dict(n_qubits=3, feature_map="z")).json()
    assert sub["status"] in ("finished", "insufficient_data") and sub["subnetwork"]["nodes"]

    tx = client.get("/api/transactions", params=dict(suspicious="true", page_size=1)).json()["items"][0]["transaction_id"]
    cmp_t = client.post("/api/quantum/compare-target", json=dict(target_type="transaction", target_id=tx, n_qubits=3)).json()
    assert cmp_t["quantum_comparison"]["predictions"][0]["quantum_kernel_svm"] is not None
    assert cmp_t["quantum_comparison"]["predictions"][0]["hybrid_quantum"] is not None
    assert client.post("/api/quantum/cancel").status_code == 200
    assert client.get("/api/quantum/history/QEXP-MISSING").status_code == 404
