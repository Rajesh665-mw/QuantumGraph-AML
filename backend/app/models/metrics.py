from __future__ import annotations

import numpy as np
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score, roc_curve)


def _down(a: np.ndarray, n: int = 60) -> list[float]:
    if len(a) <= n:
        return [round(float(x), 4) for x in a]
    idx = np.linspace(0, len(a) - 1, n).astype(int)
    return [round(float(a[i]), 4) for i in idx]


def best_f1_threshold(y, p) -> float:
    y, p = np.asarray(y), np.asarray(p)
    if y.sum() == 0:
        return 0.5
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec[:-1] * rec[:-1] / np.clip(prec[:-1] + rec[:-1], 1e-9, None)
    return float(thr[int(np.argmax(f1))]) if len(thr) else 0.5


def compute_metrics(y, score, threshold: float, with_curves: bool = True) -> dict:
    y, score = np.asarray(y).astype(int), np.asarray(score, float)
    pred = (score >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    both = len(np.unique(y)) == 2
    m = dict(
        precision=float(precision_score(y, pred, zero_division=0)), recall=float(recall_score(y, pred, zero_division=0)),
        f1=float(f1_score(y, pred, zero_division=0)), accuracy=float((pred == y).mean()) if len(y) else 0.0,
        roc_auc=float(roc_auc_score(y, score)) if both else None,
        pr_auc=float(average_precision_score(y, score)) if both else None,
        fpr=float(fp / max(fp + tn, 1)), threshold=float(threshold),
        confusion=dict(tn=int(tn), fp=int(fp), fn=int(fn), tp=int(tp)),
        prevalence=float(y.mean()) if len(y) else 0.0,
    )
    if with_curves and both:
        f, t, _ = roc_curve(y, score)
        pr, rc, _ = precision_recall_curve(y, score)
        m["roc_curve"] = dict(fpr=_down(f), tpr=_down(t))
        m["pr_curve"] = dict(recall=_down(rc[::-1]), precision=_down(pr[::-1]))
    return m
