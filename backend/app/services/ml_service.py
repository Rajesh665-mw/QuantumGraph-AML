"""Classical ML experiments: chronological split, leakage-safe windowed features, 3 classifiers."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.core.config import settings
from app.models.features import FEATURE_LABELS, FEATURE_NAMES, build_features
from app.models.metrics import best_f1_threshold, compute_metrics

MODEL_FACTORIES = {
    "logistic_regression": ("Logistic Regression", lambda seed: make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=3000, C=0.5, random_state=seed))),
    "random_forest": ("Random Forest", lambda seed: RandomForestClassifier(n_estimators=200, max_depth=12, min_samples_leaf=2, class_weight="balanced_subsample", n_jobs=-1, random_state=seed)),
    "gradient_boosting": ("Gradient Boosting", lambda seed: HistGradientBoostingClassifier(max_depth=6, learning_rate=0.08, max_iter=200, class_weight="balanced", random_state=seed)),
}
LIMITATIONS = [
    "Metrics come from a synthetic dataset whose labels were produced by the same generator that created the patterns; they say little about real-world performance.",
    "Split is chronological (first 70% train, last 30% test). Account/graph features are computed separately inside each window, so no statistics or labels cross the split.",
    "The decision threshold is tuned on the last 20% of the training window (never on test).",
    "Features use both past and future activity inside a window (retrospective AML screening), not real-time scoring.",
]


class FeatureSets:
    def __init__(self, df: pd.DataFrame, test_fraction: float = 0.3):
        d = df.sort_values("timestamp", kind="stable").reset_index(drop=True)
        cut = int(len(d) * (1 - test_fraction))
        self.train_df, self.test_df = d.iloc[:cut], d.iloc[cut:]
        self.Xtr, self.ytr = build_features(self.train_df)
        self.Xte, self.yte = build_features(self.test_df)
        self.cut_time = str(self.test_df["timestamp"].iloc[0])


class MLService:
    def __init__(self):
        self.lock = threading.RLock()
        self.results: dict | None = None
        self.models: dict = {}
        self.preds: pd.DataFrame | None = None
        self.fs: FeatureSets | None = None
        self.fingerprint: str | None = None

    @property
    def _json_path(self):
        return settings.artifacts_path / "ml_results.json"

    @property
    def _state_path(self):
        return settings.artifacts_path / "ml_state.joblib"

    def reset(self):
        with self.lock:
            self.results, self.models, self.preds, self.fs, self.fingerprint = None, {}, None, None, None
            for p in (self._json_path, self._state_path):
                p.unlink(missing_ok=True)

    def feature_sets(self, ctx, test_fraction: float = 0.3) -> FeatureSets:
        with self.lock:
            if self.fs is None or self.fingerprint != ctx.fingerprint:
                self.fs = FeatureSets(ctx.df, test_fraction)
                self.fingerprint = ctx.fingerprint
            return self.fs

    def load_cached(self, ctx) -> bool:
        with self.lock:
            if self.results and self.results.get("dataset_fingerprint") == ctx.fingerprint:
                return True
            if self._json_path.exists() and self._state_path.exists():
                try:
                    res = json.loads(self._json_path.read_text())
                    if res.get("dataset_fingerprint") == ctx.fingerprint:
                        st = joblib.load(self._state_path)
                        self.results, self.models, self.preds = res, st["models"], st["preds"]
                        self.fingerprint = ctx.fingerprint
                        return True
                except Exception:
                    return False
            return False

    def train(self, ctx, seed: int = 42, test_fraction: float = 0.3) -> dict:
        with self.lock:
            self.fs = FeatureSets(ctx.df, test_fraction)
            self.fingerprint = ctx.fingerprint
            fs = self.fs
            n_fit = int(len(fs.Xtr) * 0.8)
            Xfit, yfit, Xval, yval = fs.Xtr.iloc[:n_fit], fs.ytr.iloc[:n_fit], fs.Xtr.iloc[n_fit:], fs.ytr.iloc[n_fit:]
            out, models = [], {}
            preds = pd.DataFrame({"transaction_id": list(fs.Xtr.index) + list(fs.Xte.index),
                                  "split": ["train"] * len(fs.Xtr) + ["test"] * len(fs.Xte)}).set_index("transaction_id")
            for key, (name, make) in MODEL_FACTORIES.items():
                model = make(seed)
                t0 = time.perf_counter()
                model.fit(Xfit, yfit)
                secs = time.perf_counter() - t0
                thr = best_f1_threshold(yval, model.predict_proba(Xval)[:, 1])
                t1 = time.perf_counter()
                p_te = model.predict_proba(fs.Xte)[:, 1]
                pred_secs = time.perf_counter() - t1
                m = compute_metrics(fs.yte, p_te, thr)
                m["train_seconds"] = round(secs, 3)
                m["predict_seconds"] = round(pred_secs, 4)
                preds.loc[fs.Xtr.index, key] = model.predict_proba(fs.Xtr)[:, 1]
                preds.loc[fs.Xte.index, key] = p_te
                if key == "logistic_regression":
                    imp = np.abs(model[-1].coef_[0])
                elif key == "random_forest":
                    imp = model.feature_importances_
                else:
                    imp = permutation_importance(model, Xval, yval, scoring="average_precision", n_repeats=3, random_state=seed).importances_mean.clip(min=0)
                imp = imp / (imp.sum() or 1)
                importance = sorted([dict(feature=f, label=FEATURE_LABELS[f], value=round(float(v), 4)) for f, v in zip(FEATURE_NAMES, imp)], key=lambda d: -d["value"])
                out.append(dict(key=key, name=name, track="classical", metrics=m, importance=importance[:15]))
                models[key] = model
            best = max(out, key=lambda o: o["metrics"]["pr_auc"] or 0)
            self.models, self.preds = models, preds
            self.results = dict(
                trained=True, trained_at=datetime.now().isoformat(timespec="seconds"), dataset_fingerprint=ctx.fingerprint,
                dataset_label=ctx.stats["label"], is_synthetic=ctx.stats["is_synthetic"], seed=seed,
                split=dict(method="chronological", test_fraction=test_fraction, cut_time=fs.cut_time, train_size=len(fs.Xtr), test_size=len(fs.Xte),
                           train_positives=int(fs.ytr.sum()), test_positives=int(fs.yte.sum()), test_prevalence=float(fs.yte.mean())),
                feature_names=FEATURE_NAMES, models=out, best_model=best["key"], best_by="PR-AUC (test)", limitations=LIMITATIONS)
            self._json_path.write_text(json.dumps(self.results))
            joblib.dump(dict(models=models, preds=preds), self._state_path)
            return self.results

    # -- per-transaction predictions / contributions (used by explainability) ----------------
    def prediction_for(self, tx_id: str) -> dict | None:
        if self.preds is None or tx_id not in self.preds.index:
            return None
        row = self.preds.loc[tx_id]
        thr = {m["key"]: m["metrics"]["threshold"] for m in self.results["models"]}
        return dict(split=row["split"], models=[dict(key=k, name=MODEL_FACTORIES[k][0], probability=round(float(row[k]), 4),
                                                       predicted_suspicious=bool(row[k] >= thr[k]), threshold=round(thr[k], 4)) for k in MODEL_FACTORIES])

    def lr_contributions(self, tx_id: str, top: int = 8) -> list[dict]:
        fs = self.fs
        if fs is None or "logistic_regression" not in self.models:
            return []
        X = fs.Xtr if tx_id in fs.Xtr.index else fs.Xte if tx_id in fs.Xte.index else None
        if X is None:
            return []
        pipe = self.models["logistic_regression"]
        z = pipe[0].transform(X.loc[[tx_id]])[0]
        contrib = z * pipe[-1].coef_[0]
        items = [dict(feature=f, label=FEATURE_LABELS[f], value=round(float(X.loc[tx_id, f]), 3), contribution=round(float(c), 3)) for f, c in zip(FEATURE_NAMES, contrib)]
        return sorted(items, key=lambda d: -abs(d["contribution"]))[:top]


ml_service = MLService()
