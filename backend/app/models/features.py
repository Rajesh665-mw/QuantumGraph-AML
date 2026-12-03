"""Transaction-level ML features. Label-free; computed per time window so train/test never share statistics."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.analysis.features import compute_account_features, to_seconds
from app.core.config import PATTERN_CFG as C

FEATURE_LABELS = {
    "log_amount": "Transaction amount (log)", "amount_z": "Amount z-score (window)", "near_threshold": "Just below reporting threshold",
    "amount_vs_sender_avg": "Amount vs sender average", "amount_vs_receiver_avg": "Amount vs receiver average",
    "s_out_count": "Sender outgoing count", "s_in_count": "Sender incoming count", "s_unique_receivers": "Sender distinct receivers",
    "s_avg_out": "Sender average outgoing amount", "s_max_out": "Sender max outgoing amount", "s_pass_through": "Sender pass-through ratio",
    "s_velocity": "Sender transactions/day", "s_burst_1h": "Sender max transactions in 1h", "s_pagerank": "Sender PageRank",
    "s_betweenness": "Sender betweenness", "r_in_count": "Receiver incoming count", "r_out_count": "Receiver outgoing count",
    "r_unique_senders": "Receiver distinct senders", "r_avg_in": "Receiver average incoming amount", "r_pass_through": "Receiver pass-through ratio",
    "r_pagerank": "Receiver PageRank", "r_betweenness": "Receiver betweenness", "sender_prior_1h": "Sender transactions in previous hour",
    "hours_since_sender_received": "Hours since sender last received funds", "hours_until_receiver_sends": "Hours until receiver forwards funds",
    "method_freq": "Payment-method frequency", "currency_freq": "Currency frequency", "cross_bank": "Cross-bank transfer", "hour_of_day": "Hour of day",
}
FEATURE_NAMES = list(FEATURE_LABELS)
CAP_H = 168.0


def build_features(window: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    w = window.sort_values("timestamp", kind="stable").reset_index(drop=True)
    acc = compute_account_features(w, centrality=True)
    s, r = w["sender_account"], w["receiver_account"]
    X = pd.DataFrame(index=w["transaction_id"])
    amt = w["amount_usd"]
    X["log_amount"] = np.log1p(amt).to_numpy()
    X["amount_z"] = ((X["log_amount"] - X["log_amount"].mean()) / (X["log_amount"].std() + 1e-9)).to_numpy()
    X["near_threshold"] = ((amt >= C["structuring_threshold_usd"] * (1 - C["structuring_band"])) & (amt < C["structuring_threshold_usd"])).astype(float).to_numpy()
    X["amount_vs_sender_avg"] = (amt / s.map(acc["avg_out"]).clip(lower=1)).to_numpy()
    X["amount_vs_receiver_avg"] = (amt / r.map(acc["avg_in"]).clip(lower=1)).to_numpy()
    for src, col in [("out_count", "s_out_count"), ("in_count", "s_in_count"), ("unique_receivers", "s_unique_receivers"), ("avg_out", "s_avg_out"),
                     ("max_out", "s_max_out"), ("pass_through", "s_pass_through"), ("velocity", "s_velocity"), ("max_burst_1h", "s_burst_1h"),
                     ("pagerank", "s_pagerank"), ("betweenness", "s_betweenness")]:
        X[col] = s.map(acc[src]).to_numpy()
    for src, col in [("in_count", "r_in_count"), ("out_count", "r_out_count"), ("unique_senders", "r_unique_senders"), ("avg_in", "r_avg_in"),
                     ("pass_through", "r_pass_through"), ("pagerank", "r_pagerank"), ("betweenness", "r_betweenness")]:
        X[col] = r.map(acc[src]).to_numpy()
    ts = to_seconds(w["timestamp"])
    prior = np.zeros(len(w))
    for _, idx in w.groupby("sender_account").indices.items():
        t = ts[idx]
        prior[idx] = np.arange(1, len(t) + 1) - np.searchsorted(t, t - 3600, "left")
    X["sender_prior_1h"] = prior
    base = w[["timestamp"]].copy()
    left = pd.DataFrame({"timestamp": w["timestamp"], "k": s})
    right_in = pd.DataFrame({"timestamp": w["timestamp"], "k": r, "in_ts": w["timestamp"]})
    m = pd.merge_asof(left, right_in, on="timestamp", by="k", direction="backward", allow_exact_matches=False)
    X["hours_since_sender_received"] = ((w["timestamp"] - m["in_ts"]).dt.total_seconds() / 3600).fillna(CAP_H).clip(upper=CAP_H).to_numpy()
    left2 = pd.DataFrame({"timestamp": w["timestamp"], "k": r})
    right_out = pd.DataFrame({"timestamp": w["timestamp"], "k": s, "out_ts": w["timestamp"]})
    m2 = pd.merge_asof(left2, right_out, on="timestamp", by="k", direction="forward", allow_exact_matches=False)
    X["hours_until_receiver_sends"] = ((m2["out_ts"] - w["timestamp"]).dt.total_seconds() / 3600).fillna(CAP_H).clip(upper=CAP_H).to_numpy()
    X["method_freq"] = w["payment_method"].map(w["payment_method"].value_counts(normalize=True)).to_numpy()
    X["currency_freq"] = w["currency"].map(w["currency"].value_counts(normalize=True)).to_numpy()
    X["cross_bank"] = (w["sender_bank"] != w["receiver_bank"]).astype(float).to_numpy()
    X["hour_of_day"] = w["timestamp"].dt.hour.to_numpy().astype(float)
    X = X[FEATURE_NAMES].replace([np.inf, -np.inf], 0).fillna(0)
    return X, pd.Series(w["is_suspicious"].to_numpy(), index=X.index, name="y")
