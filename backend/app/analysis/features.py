"""Account-level and flow-level feature engineering (label-free; safe to compute on any window)."""
from __future__ import annotations

import networkx as nx
import numpy as np
import pandas as pd

from app.core.config import PATTERN_CFG as C


def to_seconds(series: pd.Series) -> np.ndarray:
    """Unit-safe epoch seconds (pandas may store datetimes as ns, us or s depending on version)."""
    s = pd.to_datetime(series)
    if getattr(s.dt, "tz", None) is not None:
        s = s.dt.tz_convert("UTC").dt.tz_localize(None)
    return ((s - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)).to_numpy().astype("int64")


def _ts(df: pd.DataFrame) -> np.ndarray:
    return to_seconds(df["timestamp"])


def max_window_count(times: np.ndarray, window_s: float) -> int:
    t = np.sort(times)
    return int((np.searchsorted(t, t + window_s, side="right") - np.arange(len(t))).max()) if len(t) else 0


def rapid_forward_events(df: pd.DataFrame) -> list[dict]:
    """Incoming transfers whose value is (mostly) forwarded within a short window. df must be time-sorted, RangeIndex."""
    ts, amt = _ts(df), df["amount_usd"].to_numpy()
    out_groups = df.groupby("sender_account").indices
    win = C["rapid_window_hours"] * 3600
    events = []
    for acct, in_idx in df.groupby("receiver_account").indices.items():
        out_idx = out_groups.get(acct)
        if out_idx is None:
            continue
        out_t, cum = ts[out_idx], np.concatenate([[0.0], np.cumsum(amt[out_idx])])
        for i in in_idx:
            if amt[i] < C["rapid_min_amount_usd"]:
                continue
            lo, hi = np.searchsorted(out_t, ts[i], "left"), np.searchsorted(out_t, ts[i] + win, "right")
            if hi <= lo:
                continue
            frac = min(1.0, (cum[hi] - cum[lo]) / amt[i])
            if frac >= C["rapid_min_fraction"]:
                events.append(dict(account=acct, in_pos=int(i), out_pos=[int(x) for x in out_idx[lo:hi]],
                                   fraction=float(frac), delay_min=float((out_t[lo] - ts[i]) / 60)))
    return events


def compute_account_features(df: pd.DataFrame, centrality: bool = True) -> pd.DataFrame:
    out = df.groupby("sender_account").agg(
        out_count=("transaction_id", "size"), total_out=("amount_usd", "sum"), avg_out=("amount_usd", "mean"),
        max_out=("amount_usd", "max"), unique_receivers=("receiver_account", "nunique"), suspicious_out=("is_suspicious", "sum"))
    inn = df.groupby("receiver_account").agg(
        in_count=("transaction_id", "size"), total_in=("amount_usd", "sum"), avg_in=("amount_usd", "mean"),
        max_in=("amount_usd", "max"), unique_senders=("sender_account", "nunique"), suspicious_in=("is_suspicious", "sum"))
    acc = out.join(inn, how="outer").fillna(0.0)
    acc.index.name = "account_id"
    pairs = pd.concat([df[["sender_account", "receiver_account"]].set_axis(["a", "b"], axis=1),
                       df[["receiver_account", "sender_account"]].set_axis(["a", "b"], axis=1)]).drop_duplicates()
    acc["unique_counterparties"] = pairs.groupby("a").size().reindex(acc.index).fillna(0)
    acc["tx_count"] = acc.in_count + acc.out_count
    acc["total_volume"] = acc.total_in + acc.total_out
    acc["max_amount"] = acc[["max_in", "max_out"]].max(axis=1)
    acc["avg_amount"] = acc.total_volume / acc.tx_count.clip(lower=1)
    acc["suspicious_count"] = acc.suspicious_in + acc.suspicious_out

    ev = pd.concat([df[["sender_account", "timestamp"]].set_axis(["a", "t"], axis=1),
                    df[["receiver_account", "timestamp"]].set_axis(["a", "t"], axis=1)])
    ev["ts"] = to_seconds(ev["t"])
    span = ev.groupby("a")["ts"].agg(["min", "max"])
    acc["first_seen"] = pd.to_datetime(span["min"].reindex(acc.index), unit="s")
    acc["last_seen"] = pd.to_datetime(span["max"].reindex(acc.index), unit="s")
    acc["active_days"] = ((span["max"] - span["min"]) / 86400).clip(lower=1.0).reindex(acc.index)
    acc["velocity"] = acc.tx_count / acc.active_days
    acc["max_burst_1h"] = pd.Series({a: max_window_count(g.to_numpy(), 3600) for a, g in ev.groupby("a")["ts"]}).reindex(acc.index).fillna(0)
    both = np.minimum(acc.total_in, acc.total_out)
    acc["pass_through"] = (both / np.maximum(np.maximum(acc.total_in, acc.total_out), 1e-9)).where((acc.total_in > 0) & (acc.total_out > 0), 0.0)
    acc["out_in_ratio"] = (acc.total_out + 1) / (acc.total_in + 1)

    rap = rapid_forward_events(df)
    acc["rapid_events"] = pd.Series([e["account"] for e in rap], dtype=object).value_counts().reindex(acc.index).fillna(0)

    bank = pd.concat([df[["sender_account", "sender_bank"]].set_axis(["a", "b"], axis=1),
                      df[["receiver_account", "receiver_bank"]].set_axis(["a", "b"], axis=1)]).drop_duplicates("a").set_index("a")["b"]
    acc["bank"] = bank.reindex(acc.index).fillna("UNKNOWN")

    if centrality:
        g = nx.DiGraph()
        pw = df.groupby(["sender_account", "receiver_account"]).size()
        g.add_weighted_edges_from([(s, r, w) for (s, r), w in pw.items()])
        pr = nx.pagerank(g, alpha=0.85, weight="weight")
        acc["pagerank"] = pd.Series(pr).reindex(acc.index).fillna(0.0)
        bt = nx.betweenness_centrality(g, k=min(100, len(g)), seed=7)
        acc["betweenness"] = pd.Series(bt).reindex(acc.index).fillna(0.0)
    else:
        acc["pagerank"] = 0.0
        acc["betweenness"] = 0.0
    return acc
