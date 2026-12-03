"""Experimental quantum / hybrid classifiers (Qiskit + Qiskit Aer). Lightweight, CPU-only, honest by construction.

Everything here is a *local classical simulation* of small quantum circuits (2-6 qubits). No quantum advantage is
claimed; metrics are whatever the experiment produces on a bounded subsample.
"""
from __future__ import annotations

import importlib
import time
import warnings
from typing import Callable

import numpy as np
from sklearn.decomposition import PCA
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MinMaxScaler, StandardScaler
from sklearn.svm import SVC

from app.models.features import FEATURE_LABELS
from app.models.metrics import compute_metrics

warnings.filterwarnings("ignore", category=DeprecationWarning, module="qiskit")

DEFAULTS = dict(
    n_qubits=4,
    top_k_features=12,
    train_size=120,
    test_size=80,
    positive_fraction=0.4,
    feature_map="zz",
    fm_reps=2,
    optimizer="cobyla",
    run_vqc=True,
    ansatz_reps=2,
    vqc_maxiter=35,
    shots=256,
    seed=42,
)
LIMITS = dict(
    n_qubits=(2, 6),
    top_k_features=(4, 24),
    train_size=(20, 240),
    test_size=(20, 200),
    fm_reps=(1, 3),
    ansatz_reps=(1, 3),
    vqc_maxiter=(5, 100),
    shots=(64, 2048),
)
SIM_LABEL = "LOCAL QUANTUM SIMULATION — Qiskit Aer SamplerV2 & Exact Statevector Simulator (CPU)"
BASIS_GATES = ["rx", "ry", "rz", "cx", "h", "p", "u", "sx", "x"]


def availability() -> dict:
    info, missing = {}, []
    for mod in ("qiskit", "qiskit_aer", "qiskit_machine_learning"):
        try:
            m = importlib.import_module(mod)
            info[mod] = getattr(m, "__version__", "unknown")
        except Exception as e:  # noqa: BLE001 - any import failure means unavailable
            missing.append(f"{mod}: {type(e).__name__}: {e}")
    return dict(
        available=not missing,
        versions=info,
        missing=missing,
        simulator="Qiskit Aer (CPU local simulator)",
        reason=None if not missing else "Missing/incompatible Qiskit packages — " + "; ".join(missing)
        + ". Activate backend\\.venv (Python 3.11) or install: pip install qiskit qiskit-aer qiskit-machine-learning",
    )


def clean_config(cfg: dict | None) -> dict:
    out = {**DEFAULTS, **(cfg or {})}
    for k, (lo, hi) in LIMITS.items():
        out[k] = int(min(hi, max(lo, int(out[k]))))
    out["positive_fraction"] = float(min(0.5, max(0.1, out["positive_fraction"])))
    out["feature_map"] = out["feature_map"] if out["feature_map"] in ("zz", "z", "angle") else "zz"
    out["optimizer"] = out["optimizer"] if out["optimizer"] in ("cobyla", "spsa") else "cobyla"
    out["run_vqc"] = bool(out["run_vqc"])
    return out


def estimate_warnings(cfg: dict) -> list[str]:
    w = []
    if cfg["n_qubits"] >= 5:
        w.append(f"{cfg['n_qubits']} qubits require {2 ** cfg['n_qubits']} statevector amplitudes per circuit evaluation; CPU simulation will be slower.")
    if cfg["train_size"] >= 180:
        w.append(f"Training size {cfg['train_size']} evaluates a {cfg['train_size']}x{cfg['train_size']} quantum kernel matrix ({cfg['train_size'] * (cfg['train_size'] + 1) // 2} state overlaps).")
    if cfg["run_vqc"] and cfg["vqc_maxiter"] >= 60:
        w.append(f"VQC with {cfg['vqc_maxiter']} iterations runs iterative shot-based circuit sampling on CPU and may take 30-90+ seconds.")
    if cfg["top_k_features"] > cfg["n_qubits"]:
        w.append(f"Top {cfg['top_k_features']} statistical features are projected via PCA into {cfg['n_qubits']} quantum rotation angles (no silent truncation).")
    return w


def build_feature_map(name: str, n_qubits: int, fm_reps: int):
    from qiskit import QuantumCircuit
    from qiskit.circuit import ParameterVector

    if name == "angle":
        x = ParameterVector("x", n_qubits)
        qc = QuantumCircuit(n_qubits, name="AngleEncoding")
        for _ in range(fm_reps):
            for i in range(n_qubits):
                qc.ry(x[i], i)
        return qc
    if name == "z":
        try:
            from qiskit.circuit.library import z_feature_map
            return z_feature_map(feature_dimension=n_qubits, reps=fm_reps)
        except ImportError:
            from qiskit.circuit.library import ZFeatureMap
            return ZFeatureMap(n_qubits, reps=fm_reps)
    try:
        from qiskit.circuit.library import zz_feature_map
        return zz_feature_map(feature_dimension=n_qubits, reps=fm_reps)
    except ImportError:
        from qiskit.circuit.library import ZZFeatureMap
        return ZZFeatureMap(n_qubits, reps=fm_reps)


def _build_ansatz(n_qubits: int, reps: int):
    try:
        from qiskit.circuit.library import real_amplitudes
        return real_amplitudes(num_qubits=n_qubits, reps=reps)
    except ImportError:
        from qiskit.circuit.library import RealAmplitudes
        return RealAmplitudes(n_qubits, reps=reps)


def circuit_info(fm, label: str, include_measurements: bool = True) -> dict:
    from qiskit import transpile

    dec = transpile(fm, basis_gates=BASIS_GATES, optimization_level=0)
    vis = dec.copy()
    if include_measurements:
        vis.measure_all()
    ops = {str(k): int(v) for k, v in vis.count_ops().items()}
    try:
        text = str(vis.draw("text", fold=110))
    except Exception:  # noqa: BLE001
        text = ""
    return dict(
        feature_map=label,
        qubits=int(vis.num_qubits),
        depth=int(vis.depth()),
        gates=ops,
        gate_count=int(sum(ops.values())),
        num_parameters=int(fm.num_parameters),
        measurements=int(vis.num_clbits),
        text=text,
    )


def _sample(X, y, n, frac, rng):
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    if len(pos) == 0 or len(neg) == 0:
        take = min(len(y), n)
        idx = rng.choice(len(y), take, replace=False)
        return X[idx], y[idx]
    n_pos = min(len(pos), max(2, int(round(n * frac))))
    n_neg = min(len(neg), max(2, n - n_pos))
    idx = np.concatenate([rng.choice(pos, n_pos, replace=False), rng.choice(neg, n_neg, replace=False)])
    rng.shuffle(idx)
    return X[idx], y[idx]


def _sig(x):
    return 1.0 / (1.0 + np.exp(-np.clip(np.asarray(x, float), -40, 40)))


def _safe_proba(model, X):
    if hasattr(model, "predict_proba"):
        p = model.predict_proba(X)
        return p[:, 1] if p.shape[1] > 1 else np.zeros(len(X))
    return _sig(model.decision_function(X))


def _quantum_measurement_features(fm, R: np.ndarray, seed: int, shots: int = 256) -> np.ndarray:
    """Encode each row into `fm`, add an entangling measurement layer, and sample on AerSampler."""
    from qiskit import transpile
    from qiskit_aer.primitives import SamplerV2 as AerSampler

    nq = fm.num_qubits
    base = transpile(fm, basis_gates=BASIS_GATES, optimization_level=0)
    # Add light parameterized entanglement before computational-basis Z measurement
    for i in range(nq - 1):
        base.cx(i, i + 1)
    if nq >= 2:
        base.ry(0.35, 0)
    base.measure_all()

    params = list(base.parameters)
    circuits = [base.assign_parameters({p: float(v) for p, v in zip(params, row)}) for row in R]
    sampler = AerSampler(seed=seed)
    job = sampler.run(circuits, shots=shots)
    pub_results = job.result()

    feats = []
    for res in pub_results:
        counts = res.data.meas.get_counts() if hasattr(res.data, "meas") else res.join_data().get_counts()
        tot = max(sum(counts.values()), 1)
        z_exp = np.zeros(nq, dtype=float)
        zz_exp = np.zeros(max(nq - 1, 0), dtype=float)
        hamming = 0.0
        for bitstr, cnt in counts.items():
            # Qiskit bitstrings are little-endian (rightmost char = qubit 0)
            bits = [1.0 if ch == "0" else -1.0 for ch in reversed(bitstr.zfill(nq))]
            w = cnt / tot
            for q in range(nq):
                z_exp[q] += w * bits[q]
            for q in range(nq - 1):
                zz_exp[q] += w * bits[q] * bits[q + 1]
            hamming += w * (bitstr.count("1") / nq)
        feats.append(np.concatenate([z_exp, zz_exp, [hamming]]))
    return np.asarray(feats, dtype=float)


def prepare_reduced_features(Xtr_df, ytr, Xte_df, yte, cfg: dict):
    """Select top-k features, standardize, reduce via PCA to n_qubits, and scale to [0, pi]."""
    rng = np.random.default_rng(cfg["seed"])
    nq = cfg["n_qubits"]
    Xa, ya = _sample(Xtr_df.to_numpy(), ytr.to_numpy(), cfg["train_size"], cfg["positive_fraction"], rng)
    Xb, yb = _sample(Xte_df.to_numpy(), yte.to_numpy(), cfg["test_size"], cfg["positive_fraction"], rng)
    return fit_transform_reduced(Xa, ya, Xb, yb, list(Xtr_df.columns), cfg)


def fit_transform_reduced(Xa: np.ndarray, ya: np.ndarray, Xb: np.ndarray, yb: np.ndarray, col_names: list[str], cfg: dict):
    nq = cfg["n_qubits"]
    k_feat = min(cfg["top_k_features"], Xa.shape[1])
    k_feat = max(k_feat, min(nq, Xa.shape[1]))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sel = SelectKBest(f_classif, k=k_feat).fit(Xa, ya)
    mask = sel.get_support()
    scores = np.nan_to_num(sel.scores_, nan=0.0)
    selected_features = sorted(
        [
            dict(feature=col_names[i], label=FEATURE_LABELS.get(col_names[i], col_names[i]), f_score=round(float(scores[i]), 2))
            for i in np.flatnonzero(mask)
        ],
        key=lambda d: -d["f_score"],
    )
    Xa_sel, Xb_sel = sel.transform(Xa), sel.transform(Xb)
    sc = StandardScaler().fit(Xa_sel)
    n_comp = min(nq, Xa_sel.shape[1], Xa_sel.shape[0])
    pca = PCA(n_components=n_comp, random_state=cfg["seed"]).fit(sc.transform(Xa_sel))
    mm = MinMaxScaler((0, np.pi)).fit(pca.transform(sc.transform(Xa_sel)))

    def transform(X):
        Z = mm.transform(pca.transform(sc.transform(sel.transform(X))))
        if Z.shape[1] < nq:
            Z = np.pad(Z, ((0, 0), (0, nq - Z.shape[1])))
        return np.clip(Z, 0.0, np.pi)

    Ra, Rb = transform(Xa), transform(Xb)
    explained = float(pca.explained_variance_ratio_.sum())
    return dict(
        Xa=Xa, ya=ya, Xb=Xb, yb=yb, Ra=Ra, Rb=Rb,
        selected_features=selected_features,
        pca_explained_variance=round(explained, 4),
        transform=transform,
    )


def run_experiment(
    Xtr_df,
    ytr,
    Xte_df,
    yte,
    config: dict | None = None,
    progress: Callable[[str], None] = lambda m: None,
) -> dict:
    av = availability()
    if not av["available"]:
        return dict(status="unavailable", available=False, reason=av["reason"], simulator=None)

    from qiskit_machine_learning.kernels import FidelityStatevectorKernel

    cfg = clean_config(config)
    nq = cfg["n_qubits"]
    warn_list = estimate_warnings(cfg)

    progress(f"Sampling stratified/enriched subsets (train={cfg['train_size']}, test={cfg['test_size']})")
    prep = prepare_reduced_features(Xtr_df, ytr, Xte_df, yte, cfg)
    ya, yb, Ra, Rb = prep["ya"], prep["yb"], prep["Ra"], prep["Rb"]

    if len(np.unique(ya)) < 2:
        return dict(
            status="error",
            available=True,
            error="Training subset contains only a single class; cannot fit binary classifiers. Increase train_size or adjust dataset.",
            config=cfg,
        )

    single_test_class = len(np.unique(yb)) < 2
    if single_test_class:
        warn_list.append("Test subset contains only one class; ROC-AUC and PR-AUC are undefined for this split.")

    results = []
    failed_models = []

    def add(key, name, track, train_s, pred_s, score, threshold=0.5, extra=None):
        m = compute_metrics(yb, score, threshold, with_curves=True)
        m["train_seconds"] = round(float(train_s), 3)
        m["predict_seconds"] = round(float(pred_s), 4)
        results.append(dict(key=key, name=name, track=track, metrics=m, **(extra or {})))

    # --- 1-4: Fair Classical Baselines on identical reduced features & split ---
    progress("Training 4 classical baselines (LR, RF, Gradient Boosting, SVM-RBF) on identical reduced features")
    classical_specs = [
        ("classical_lr_reduced", f"Logistic Regression ({nq}f)", LogisticRegression(class_weight="balanced", max_iter=2000, random_state=cfg["seed"])),
        ("classical_rf_reduced", f"Random Forest ({nq}f)", RandomForestClassifier(n_estimators=150, max_depth=8, class_weight="balanced_subsample", random_state=cfg["seed"])),
        ("classical_gb_reduced", f"Gradient Boosting ({nq}f)", HistGradientBoostingClassifier(max_depth=5, max_iter=120, class_weight="balanced", random_state=cfg["seed"])),
        ("classical_svm_rbf", f"Classical SVM-RBF ({nq}f)", SVC(kernel="rbf", class_weight="balanced", random_state=cfg["seed"])),
    ]
    p_lr = None
    for key, name, clf in classical_specs:
        try:
            t0 = time.perf_counter()
            clf.fit(Ra, ya)
            t_tr = time.perf_counter() - t0
            t1 = time.perf_counter()
            scores = _safe_proba(clf, Rb)
            t_pr = time.perf_counter() - t1
            if key == "classical_lr_reduced":
                p_lr = scores
            add(key, name, "classical_baseline", t_tr, t_pr, scores, extra=dict(simulator="Classical CPU (scikit-learn)"))
        except Exception as e:  # noqa: BLE001
            failed_models.append(dict(key=key, name=name, error=f"{type(e).__name__}: {e}"))

    # --- 5: Quantum Kernel SVM ---
    fm_names = {"zz": "ZZFeatureMap", "z": "ZFeatureMap", "angle": "AngleEncoding (RY)"}
    fm_label = fm_names[cfg["feature_map"]]
    fm = build_feature_map(cfg["feature_map"], nq, cfg["fm_reps"])

    progress(f"Computing Quantum Kernel matrix via {fm_label} ({nq} qubits, exact statevector)")
    try:
        kernel = FidelityStatevectorKernel(feature_map=fm)
        t0 = time.perf_counter()
        Ka = kernel.evaluate(Ra)
        qsvc = SVC(kernel="precomputed", class_weight="balanced", random_state=cfg["seed"]).fit(Ka, ya)
        t_qk_tr = time.perf_counter() - t0
        t1 = time.perf_counter()
        Kb = kernel.evaluate(Rb, Ra)
        s_qk = _sig(qsvc.decision_function(Kb))
        t_qk_pr = time.perf_counter() - t1
        add(
            "quantum_kernel_svm",
            "Quantum Kernel SVM",
            "quantum",
            t_qk_tr,
            t_qk_pr,
            s_qk,
            extra=dict(
                simulator="Qiskit FidelityStatevectorKernel (exact CPU statevector)",
                detail=f"{fm_label}, reps={cfg['fm_reps']}, {nq} qubits, kernel matrix {Ka.shape[0]}x{Ka.shape[0]}",
            ),
        )
    except Exception as e:  # noqa: BLE001
        failed_models.append(dict(key="quantum_kernel_svm", name="Quantum Kernel SVM", error=f"{type(e).__name__}: {e}"))

    # --- 6: Variational Quantum Classifier (VQC) ---
    if cfg["run_vqc"]:
        progress(f"Training Variational Quantum Classifier ({cfg['optimizer'].upper()}, maxiter={cfg['vqc_maxiter']}) on AerSampler")
        try:
            from qiskit import transpile
            from qiskit_aer.primitives import SamplerV2 as AerSampler
            from qiskit_machine_learning.algorithms import VQC
            from qiskit_machine_learning.optimizers import COBYLA, SPSA

            opt = COBYLA(maxiter=cfg["vqc_maxiter"]) if cfg["optimizer"] == "cobyla" else SPSA(maxiter=cfg["vqc_maxiter"])
            ansatz = _build_ansatz(nq, cfg["ansatz_reps"])
            t0 = time.perf_counter()
            vqc = VQC(
                feature_map=transpile(fm, basis_gates=BASIS_GATES, optimization_level=0),
                ansatz=transpile(ansatz, basis_gates=BASIS_GATES, optimization_level=0),
                optimizer=opt,
                sampler=AerSampler(default_shots=cfg["shots"], seed=cfg["seed"]),
            )
            vqc.fit(Ra, np.eye(2)[ya])
            t_vqc_tr = time.perf_counter() - t0
            t1 = time.perf_counter()
            pr = vqc.predict_proba(Rb)
            t_vqc_pr = time.perf_counter() - t1
            add(
                "quantum_vqc",
                "Variational Quantum Classifier (VQC)",
                "quantum",
                t_vqc_tr,
                t_vqc_pr,
                pr[:, 1],
                extra=dict(
                    simulator=f"Qiskit Aer SamplerV2 ({cfg['shots']} shots, CPU)",
                    detail=f"{fm_label} + RealAmplitudes reps={cfg['ansatz_reps']}, {cfg['optimizer'].upper()} maxiter={cfg['vqc_maxiter']}, {len(vqc.weights)} parameters",
                ),
            )
        except Exception as e:  # noqa: BLE001
            failed_models.append(dict(key="quantum_vqc", name="Variational Quantum Classifier (VQC)", error=f"{type(e).__name__}: {e}"))

    # --- 7: Genuine Hybrid Quantum-Classical Model (Quantum Circuit Measurements + Classical Classifier) ---
    progress(f"Executing Hybrid Quantum-Classical circuit measurements ({nq} qubits, AerSampler {cfg['shots']} shots)")
    try:
        t0 = time.perf_counter()
        Qa = _quantum_measurement_features(fm, Ra, seed=cfg["seed"], shots=cfg["shots"])
        Ha = np.hstack([Ra, Qa])
        hyb_clf = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000, random_state=cfg["seed"]))
        hyb_clf.fit(Ha, ya)
        t_hyb_tr = time.perf_counter() - t0

        t1 = time.perf_counter()
        Qb = _quantum_measurement_features(fm, Rb, seed=cfg["seed"] + 1, shots=cfg["shots"])
        Hb = np.hstack([Rb, Qb])
        p_hyb = hyb_clf.predict_proba(Hb)[:, 1]
        t_hyb_pr = time.perf_counter() - t1
        add(
            "hybrid",
            "Hybrid Quantum-Classical (Circuit + LR)",
            "hybrid",
            t_hyb_tr,
            t_hyb_pr,
            p_hyb,
            extra=dict(
                simulator=f"Qiskit Aer SamplerV2 ({cfg['shots']} shots) + scikit-learn LogisticRegression",
                detail=f"{fm_label} + CX entanglement measured in Z/ZZ basis ({Qa.shape[1]} quantum observables concatenated with {nq} PCA features)",
            ),
        )
    except Exception as e:  # noqa: BLE001
        failed_models.append(dict(key="hybrid", name="Hybrid Quantum-Classical (Circuit + LR)", error=f"{type(e).__name__}: {e}"))

    cinfo = circuit_info(fm, fm_label, include_measurements=True)
    best = max(results, key=lambda r: r["metrics"]["pr_auc"] if r["metrics"]["pr_auc"] is not None else r["metrics"]["f1"]) if results else None
    dim_note = (
        f"Top {len(prep['selected_features'])} features selected on the training subset via ANOVA F-score, "
        f"standardized, and projected via PCA into {nq} rotation angles in [0, pi] "
        f"(preserving {prep['pca_explained_variance']:.1%} variance)."
    )

    return dict(
        status="finished" if results else "error",
        available=True,
        simulator=SIM_LABEL,
        config=cfg,
        versions=av["versions"],
        warnings=warn_list,
        failed_models=failed_models,
        selected_features=prep["selected_features"],
        dimensionality_reduction_note=dim_note,
        data=dict(
            train_samples=len(ya),
            test_samples=len(yb),
            train_positive=int(ya.sum()),
            test_positive=int(yb.sum()),
            test_prevalence=float(yb.mean()),
            pca_explained_variance=prep["pca_explained_variance"],
            note="Subsets are bounded and positive-enriched for tractable CPU simulation; all preprocessing is fitted strictly on the training subset.",
        ),
        circuit=cinfo,
        models=results,
        best_model=best["key"] if best else None,
        best_by="PR-AUC (same-subsample test)",
        disclaimer="LOCAL QUANTUM SIMULATION ONLY. Quantum results are simulated classically on a bounded synthetic/sampled subset. No quantum advantage, speedup, or production deployment readiness is claimed.",
    )


def run_subnetwork_analysis(
    sub_df,
    node_stats: list[dict],
    X_sub,
    y_sub,
    n_qubits: int = 3,
    feature_map: str = "zz",
    include_vqc: bool = False,
    seed: int = 42,
) -> dict:
    """Run bounded classical vs quantum experimental analysis on a selected Network Intelligence subnetwork."""
    av = availability()
    cfg = clean_config(dict(n_qubits=n_qubits, feature_map=feature_map, run_vqc=include_vqc, seed=seed, top_k_features=min(8, X_sub.shape[1])))
    n_tx = len(X_sub)
    n_pos = int(y_sub.sum())
    n_neg = int(n_tx - n_pos)

    base_out = dict(
        subnetwork=dict(
            account_count=len(node_stats),
            transaction_count=n_tx,
            suspicious_count=n_pos,
            normal_count=n_neg,
            nodes=node_stats[:30],
        ),
        availability=av,
        config=cfg,
        simulator=SIM_LABEL if av["available"] else "Unavailable",
        limitations=[
            "Subnetwork experiments run on small transaction samples extracted from the selected graph region.",
            "Metrics reflect separability inside this local subnetwork only, not global AML generalization.",
        ],
    )

    if n_tx < 12 or n_pos < 3 or n_neg < 3:
        base_out.update(
            status="insufficient_data",
            reason=f"Selected subnetwork has {n_tx} transactions ({n_pos} suspicious, {n_neg} normal). Need at least 12 transactions with >= 3 in each class for a train/test comparison.",
            models=[],
        )
        return base_out

    # Chronological 65/35 split inside the subnetwork (capped to keep CPU quantum kernel bounded)
    cap = min(n_tx, 140)
    if n_tx > cap:
        # Keep all positives up to cap//2 plus top recent normals
        pos_idx = np.flatnonzero(y_sub.to_numpy() == 1)[: cap // 2]
        neg_idx = np.flatnonzero(y_sub.to_numpy() == 0)[: cap - len(pos_idx)]
        take = np.sort(np.concatenate([pos_idx, neg_idx]))
        X_use, y_use = X_sub.iloc[take], y_sub.iloc[take]
    else:
        X_use, y_use = X_sub, y_sub

    cut = max(6, int(len(X_use) * 0.65))
    Xa_df, ya_s = X_use.iloc[:cut], y_use.iloc[:cut]
    Xb_df, yb_s = X_use.iloc[cut:], y_use.iloc[cut:]
    if len(np.unique(ya_s)) < 2 or len(np.unique(yb_s)) < 2:
        # Fallback to stratified split when chronological cut puts all positives on one side
        from sklearn.model_selection import train_test_split
        Xa_df, Xb_df, ya_s, yb_s = train_test_split(X_use, y_use, test_size=0.35, stratify=y_use, random_state=seed)

    prep = fit_transform_reduced(Xa_df.to_numpy(), ya_s.to_numpy(), Xb_df.to_numpy(), yb_s.to_numpy(), list(X_use.columns), cfg)
    ya, yb, Ra, Rb = prep["ya"], prep["yb"], prep["Ra"], prep["Rb"]
    models = []

    def add_m(key, name, track, t_tr, t_pr, scores, extra=None):
        m = compute_metrics(yb, scores, 0.5, with_curves=False)
        m["train_seconds"] = round(float(t_tr), 3)
        m["predict_seconds"] = round(float(t_pr), 4)
        models.append(dict(key=key, name=name, track=track, metrics=m, **(extra or {})))

    for key, name, clf in [
        ("classical_lr", f"Classical LR ({cfg['n_qubits']}f)", LogisticRegression(class_weight="balanced", max_iter=1500, random_state=seed)),
        ("classical_svm_rbf", f"Classical SVM-RBF ({cfg['n_qubits']}f)", SVC(kernel="rbf", class_weight="balanced", random_state=seed)),
    ]:
        t0 = time.perf_counter(); clf.fit(Ra, ya); t_tr = time.perf_counter() - t0
        t1 = time.perf_counter(); sc = _safe_proba(clf, Rb); t_pr = time.perf_counter() - t1
        add_m(key, name, "classical_baseline", t_tr, t_pr, sc)

    if av["available"]:
        from qiskit_machine_learning.kernels import FidelityStatevectorKernel
        fm = build_feature_map(cfg["feature_map"], cfg["n_qubits"], cfg["fm_reps"])
        kernel = FidelityStatevectorKernel(feature_map=fm)
        t0 = time.perf_counter()
        Ka = kernel.evaluate(Ra)
        qsvc = SVC(kernel="precomputed", class_weight="balanced", random_state=seed).fit(Ka, ya)
        t_qk_tr = time.perf_counter() - t0
        t1 = time.perf_counter()
        s_qk = _sig(qsvc.decision_function(kernel.evaluate(Rb, Ra)))
        t_qk_pr = time.perf_counter() - t1
        add_m("quantum_kernel_svm", "Quantum Kernel SVM", "quantum", t_qk_tr, t_qk_pr, s_qk,
              extra=dict(simulator="FidelityStatevectorKernel (CPU)"))

        t0 = time.perf_counter()
        Qa = _quantum_measurement_features(fm, Ra, seed=seed, shots=128)
        hyb = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1500, random_state=seed)).fit(np.hstack([Ra, Qa]), ya)
        t_h_tr = time.perf_counter() - t0
        t1 = time.perf_counter()
        Qb = _quantum_measurement_features(fm, Rb, seed=seed + 1, shots=128)
        p_h = hyb.predict_proba(np.hstack([Rb, Qb]))[:, 1]
        t_h_pr = time.perf_counter() - t1
        add_m("hybrid", "Hybrid Quantum-Classical", "hybrid", t_h_tr, t_h_pr, p_h,
              extra=dict(simulator="AerSamplerV2 (128 shots) + LR"))

        base_out["circuit"] = circuit_info(fm, cfg["feature_map"].upper(), include_measurements=True)

    best = max(models, key=lambda r: r["metrics"]["pr_auc"] if r["metrics"]["pr_auc"] is not None else r["metrics"]["f1"])
    base_out.update(
        status="finished",
        train_samples=len(ya),
        test_samples=len(yb),
        pca_explained_variance=prep["pca_explained_variance"],
        selected_features=prep["selected_features"],
        models=models,
        best_model=best["key"],
    )
    return base_out


def compare_target_with_quantum(
    Xtr_df,
    ytr,
    X_target_df,
    n_qubits: int = 4,
    feature_map: str = "zz",
    seed: int = 42,
) -> dict:
    """Fit bounded classical & quantum models on a training subsample and score target transaction(s)."""
    av = availability()
    cfg = clean_config(dict(n_qubits=n_qubits, feature_map=feature_map, train_size=80, test_size=20, run_vqc=False, seed=seed))
    rng = np.random.default_rng(seed)
    Xa, ya = _sample(Xtr_df.to_numpy(), ytr.to_numpy(), cfg["train_size"], cfg["positive_fraction"], rng)
    Xt = X_target_df.to_numpy()
    prep = fit_transform_reduced(Xa, ya, Xt, np.zeros(len(Xt), dtype=int), list(Xtr_df.columns), cfg)
    Ra, Rt = prep["Ra"], prep["Rb"]

    lr = LogisticRegression(class_weight="balanced", max_iter=1500, random_state=seed).fit(Ra, ya)
    svm = SVC(kernel="rbf", class_weight="balanced", random_state=seed).fit(Ra, ya)
    p_lr = _safe_proba(lr, Rt)
    p_svm = _safe_proba(svm, Rt)

    out = dict(
        available=av["available"],
        simulator=SIM_LABEL if av["available"] else av["reason"],
        config=dict(n_qubits=n_qubits, feature_map=feature_map, train_samples=len(ya), pca_explained_variance=prep["pca_explained_variance"]),
        predictions=[],
        limitations=[
            "Experimental quantum predictions come from models fitted on an 80-sample PCA-reduced subset using local CPU simulation.",
            "Rule-based risk score and full-split Classical ML remain the authoritative AML indicators.",
        ],
    )

    p_qsvm, p_hyb = None, None
    t_q = 0.0
    if av["available"] and len(np.unique(ya)) >= 2:
        from qiskit_machine_learning.kernels import FidelityStatevectorKernel
        t0 = time.perf_counter()
        fm = build_feature_map(feature_map, n_qubits, cfg["fm_reps"])
        kernel = FidelityStatevectorKernel(feature_map=fm)
        Ka = kernel.evaluate(Ra)
        qsvc = SVC(kernel="precomputed", class_weight="balanced", random_state=seed).fit(Ka, ya)
        p_qsvm = _sig(qsvc.decision_function(kernel.evaluate(Rt, Ra)))

        Qa = _quantum_measurement_features(fm, Ra, seed=seed, shots=128)
        hyb = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1500, random_state=seed)).fit(np.hstack([Ra, Qa]), ya)
        Qt = _quantum_measurement_features(fm, Rt, seed=seed + 1, shots=128)
        p_hyb = hyb.predict_proba(np.hstack([Rt, Qt]))[:, 1]
        t_q = round(time.perf_counter() - t0, 3)

    out["runtime_seconds"] = t_q
    for i, tx_id in enumerate(X_target_df.index):
        c_prob = float(p_lr[i])
        q_prob = float(p_qsvm[i]) if p_qsvm is not None else None
        h_prob = float(p_hyb[i]) if p_hyb is not None else None
        out["predictions"].append(dict(
            transaction_id=str(tx_id),
            classical_lr_reduced=round(c_prob, 4),
            classical_svm_reduced=round(float(p_svm[i]), 4),
            quantum_kernel_svm=round(q_prob, 4) if q_prob is not None else None,
            hybrid_quantum=round(h_prob, 4) if h_prob is not None else None,
            diff_qsvm_vs_lr=round(q_prob - c_prob, 4) if q_prob is not None else None,
            diff_hybrid_vs_lr=round(h_prob - c_prob, 4) if h_prob is not None else None,
        ))
    return out
