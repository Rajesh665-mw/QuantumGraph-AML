"""Modular suspicious-pattern detectors. Each returns pattern dicts:
pattern_id, pattern_type, accounts, transactions (transaction_ids), risk_score, confidence, explanation, details."""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

from app.analysis.features import _ts, max_window_count, rapid_forward_events
from app.core.config import PATTERN_CFG as C


class _Ctx:
    """Pre-computed arrays shared by detectors."""

    def __init__(self, df: pd.DataFrame):
        self.df = df
        self.ts = _ts(df)
        self.amt = df["amount_usd"].to_numpy()
        self.S = df["sender_account"].to_numpy()
        self.R = df["receiver_account"].to_numpy()
        self.ids = df["transaction_id"].to_numpy()
        self.by_pair: dict[tuple, np.ndarray] = {}
        for (s, r), idx in df.groupby(["sender_account", "receiver_account"]).indices.items():
            self.by_pair[(s, r)] = self.ts[idx]
        self.by_sender = {a: i for a, i in df.groupby("sender_account").indices.items()}
        self.by_receiver = {a: i for a, i in df.groupby("receiver_account").indices.items()}

    def recurring_fraction(self, pairs, t_lo, t_hi) -> float:
        gap = C["recurring_gap_days"] * 86400
        if not pairs:
            return 0.0
        hit = sum(1 for p in pairs if ((self.by_pair[p] < t_lo - gap) | (self.by_pair[p] > t_hi + gap)).any())
        return hit / len(pairs)


def _best_window(times, keys, window_s, min_distinct):
    """Two-pointer: window (by time) with the most distinct keys. Returns (lo, hi) indices or None."""
    best, n, j, cnt = None, len(times), 0, defaultdict(int)
    distinct = 0
    for i in range(n):
        cnt[keys[i]] += 1
        distinct += cnt[keys[i]] == 1
        while times[i] - times[j] > window_s:
            cnt[keys[j]] -= 1
            distinct -= cnt[keys[j]] == 0
            j += 1
        if distinct >= min_distinct and (best is None or distinct > best[0]):
            best = (distinct, j, i + 1)
    return best


def _clip(x, lo=0.0, hi=100.0):
    return float(max(lo, min(hi, x)))


def detect_fans(cx: _Ctx, kind: str) -> list[dict]:
    """kind='fan_in' (many->one) or 'fan_out' (one->many)."""
    hub_idx = cx.by_receiver if kind == "fan_in" else cx.by_sender
    hub_arr, other_arr = (cx.R, cx.S) if kind == "fan_in" else (cx.S, cx.R)
    window = (C["fan_window_hours"] if kind == "fan_in" else C["fan_out_window_hours"]) * 3600
    out = []
    for hub, idx in hub_idx.items():
        if len(idx) < C["fan_min_counterparties"]:
            continue
        w = _best_window(cx.ts[idx], other_arr[idx], window, C["fan_min_counterparties"])
        if not w:
            continue
        n_distinct, lo, hi = w
        sel = idx[lo:hi]
        total, median = cx.amt[sel].sum(), float(np.median(cx.amt[sel]))
        if total < C["fan_min_total_usd"] or median < C["fan_min_median_usd"]:
            continue
        others = sorted(set(other_arr[sel]))
        t_lo, t_hi = cx.ts[sel].min(), cx.ts[sel].max()
        pairs = [(o, hub) if kind == "fan_in" else (hub, o) for o in others]
        rec = cx.recurring_fraction(pairs, t_lo, t_hi)
        # pass-through evidence: hub forwards/receives the opposite way shortly after
        opp_idx = (cx.by_sender if kind == "fan_in" else cx.by_receiver).get(hub, np.array([], int))
        if kind == "fan_in":
            opp = opp_idx[(cx.ts[opp_idx] >= t_lo) & (cx.ts[opp_idx] <= t_hi + 72 * 3600)]
        else:
            opp = opp_idx[(cx.ts[opp_idx] <= t_hi) & (cx.ts[opp_idx] >= t_lo - 24 * 3600)]
        pass_frac = min(1.0, cx.amt[opp].sum() / total) if len(opp) and total > 0 else 0.0
        strength = min(1.0, n_distinct / (3 * C["fan_min_counterparties"]))
        risk = (40 + 40 * strength + (12 if pass_frac >= 0.7 else 0)) * (1 - 0.65 * rec)
        conf = min(1.0, 0.5 + 0.5 * min(1.0, (n_distinct - C["fan_min_counterparties"] + 1) / C["fan_min_counterparties"])) * (1 - 0.5 * rec)
        verb = ("received funds from" if kind == "fan_in" else "sent funds to")
        expl = (f"Account {hub} {verb} {n_distinct} distinct accounts within {round((t_hi - t_lo) / 3600, 1)}h "
                f"(total ${total:,.0f}, median ${median:,.0f}).")
        if pass_frac >= 0.7:
            expl += " The funds were moved on shortly after, consistent with a collection/dispersal hub."
        if rec >= 0.5:
            expl += f" {rec:.0%} of these relationships repeat on a regular cadence (payroll-like), so risk is discounted."
        out.append(dict(pattern_type=kind, accounts=[hub] + others, transactions=[str(x) for x in cx.ids[sel]],
                        risk_score=round(_clip(risk), 1), confidence=round(_clip(conf, 0, 1), 2), explanation=expl,
                        details=dict(hub=hub, distinct_counterparties=int(n_distinct), total_usd=float(total),
                                     recurring_fraction=round(rec, 2), pass_through_fraction=round(pass_frac, 2),
                                     start=str(pd.to_datetime(t_lo, unit="s")), end=str(pd.to_datetime(t_hi, unit="s")),
                                     roles={hub: "hub"})))
    return out


def _trace_flows(cx: _Ctx):
    """Time-respecting DFS over amount-preserving hops. Yields layering chains and cycles."""
    chains, cycles = [], []
    hop_l, hop_c = C["layer_hop_window_hours"] * 3600, C["cycle_hop_window_hours"] * 3600
    n = len(cx.ts)

    def nxt(last, win, min_ratio):
        idx = cx.by_sender.get(cx.R[last])
        if idx is None:
            return []
        t = cx.ts[idx]
        lo, hi = np.searchsorted(t, cx.ts[last], "left"), np.searchsorted(t, cx.ts[last] + win, "right")
        a = cx.amt[last]
        res = [j for j in idx[lo:hi] if j != last and a * min_ratio <= cx.amt[j] <= a * 1.01]
        return res[:5]

    # layering chains
    def dfs_l(path):
        ext = False
        if len(path) < C["layer_max_hops"]:
            visited = {cx.S[path[0]]} | {cx.R[p] for p in path}
            for j in nxt(path[-1], hop_l, C["layer_min_ratio"]):
                if cx.R[j] in visited:
                    continue
                ext = True
                dfs_l(path + [j])
        if not ext and len(path) >= C["layer_min_hops"]:
            chains.append(path)

    # cycles
    def dfs_c(path, start):
        if len(path) >= C["cycle_max_len"]:
            return
        visited = {cx.S[path[0]]} | {cx.R[p] for p in path}
        for j in nxt(path[-1], hop_c, C["cycle_min_ratio"]):
            if cx.R[j] == start and len(path) + 1 >= C["cycle_min_len"]:
                cycles.append(path + [j])
            elif cx.R[j] not in visited:
                dfs_c(path + [j], start)

    for i in range(n):
        dfs_l([i])
        dfs_c([i], cx.S[i])
    return chains, cycles


def detect_layering_and_cycles(cx: _Ctx) -> list[dict]:
    chains, cycles = _trace_flows(cx)
    out, covered = [], set()
    for path in sorted(chains, key=len, reverse=True):
        if all(p in covered for p in path):
            continue
        covered.update(path)
        accts = [cx.S[path[0]]] + [cx.R[p] for p in path]
        span_h = (cx.ts[path[-1]] - cx.ts[path[0]]) / 3600
        kept = cx.amt[path[-1]] / cx.amt[path[0]]
        risk = 55 + 8 * (len(path) - C["layer_min_hops"]) + (10 if span_h < 6 else 0) + (7 if kept > 0.9 else 0)
        conf = min(1.0, 0.55 + 0.1 * (len(path) - C["layer_min_hops"] + 1) + (0.1 if kept > 0.9 else 0))
        roles = {a: "intermediary" for a in accts[1:-1]} | {accts[0]: "origin", accts[-1]: "destination"}
        out.append(dict(pattern_type="layering", accounts=accts, transactions=[str(cx.ids[p]) for p in path],
                        risk_score=round(_clip(risk), 1), confidence=round(_clip(conf, 0, 1), 2),
                        explanation=(f"Funds passed through {len(accts) - 2} intermediary accounts in {len(path)} hops over "
                                     f"{span_h:.1f}h, retaining {kept:.0%} of the original ${cx.amt[path[0]]:,.0f}."),
                        details=dict(hops=len(path), span_hours=round(span_h, 2), retained_fraction=round(float(kept), 3), roles=roles,
                                     start=str(pd.to_datetime(cx.ts[path[0]], unit="s")), end=str(pd.to_datetime(cx.ts[path[-1]], unit="s")))))
    seen = set()
    for path in sorted(cycles, key=len):
        key = frozenset(path)
        if key in seen:
            continue
        seen.add(key)
        accts = [cx.S[p] for p in path]
        span_h = (cx.ts[path[-1]] - cx.ts[path[0]]) / 3600
        kept = cx.amt[path[-1]] / cx.amt[path[0]]
        risk = 62 + 5 * (len(path) - 3) + (10 if span_h < 24 else 0) + (8 if kept > 0.9 else 0)
        out.append(dict(pattern_type="circular", accounts=accts, transactions=[str(cx.ids[p]) for p in path],
                        risk_score=round(_clip(risk), 1), confidence=round(_clip(0.6 + 0.1 * (len(path) - 2), 0, 1), 2),
                        explanation=(f"Funds left {accts[0]} and returned to it after {len(path)} transfers through "
                                     f"{len(accts) - 1} other accounts over {span_h:.1f}h (about {kept:.0%} of ${cx.amt[path[0]]:,.0f} returned)."),
                        details=dict(cycle_length=len(path), span_hours=round(span_h, 2), returned_fraction=round(float(kept), 3),
                                     roles={a: "cycle" for a in accts}, start=str(pd.to_datetime(cx.ts[path[0]], unit="s")),
                                     end=str(pd.to_datetime(cx.ts[path[-1]], unit="s")))))
    return out


def detect_rapid(cx: _Ctx) -> list[dict]:
    by_acct = defaultdict(list)
    for e in rapid_forward_events(cx.df):
        by_acct[e["account"]].append(e)
    out = []
    for acct, evs in by_acct.items():
        if len(evs) < C["rapid_min_events"]:
            continue
        tx_pos = sorted({e["in_pos"] for e in evs} | {p for e in evs for p in e["out_pos"]})
        med_delay = float(np.median([e["delay_min"] for e in evs]))
        risk = 55 + 7 * min(len(evs), 5) + (8 if med_delay < 30 else 0)
        accts = sorted({acct} | {cx.S[p] for p in tx_pos} | {cx.R[p] for p in tx_pos})
        out.append(dict(pattern_type="rapid_movement", accounts=[acct] + [a for a in accts if a != acct],
                        transactions=[str(cx.ids[p]) for p in tx_pos], risk_score=round(_clip(risk), 1),
                        confidence=round(_clip(0.5 + 0.1 * len(evs), 0, 1), 2),
                        explanation=(f"Account {acct} forwarded at least {C['rapid_min_fraction']:.0%} of incoming funds within "
                                     f"{C['rapid_window_hours']}h on {len(evs)} occasions (median delay {med_delay:.0f} min)."),
                        details=dict(events=len(evs), median_delay_min=round(med_delay, 1), roles={acct: "pass-through"},
                                     start=str(pd.to_datetime(cx.ts[tx_pos[0]], unit="s")), end=str(pd.to_datetime(cx.ts[tx_pos[-1]], unit="s")))))
    return out


def detect_bursts(cx: _Ctx) -> list[dict]:
    out, win = [], C["burst_window_minutes"] * 60
    for acct, idx in cx.by_sender.items():
        if len(idx) < C["burst_min_txns"]:
            continue
        t = cx.ts[idx]
        run = np.searchsorted(t, t + win, side="right") - np.arange(len(t))
        i = int(run.argmax())
        if run[i] < C["burst_min_txns"]:
            continue
        sel = idx[i:i + run[i]]
        others = sorted(set(cx.R[sel]))
        pairs = [(acct, o) for o in others]
        rec = cx.recurring_fraction(pairs, cx.ts[sel].min(), cx.ts[sel].max())
        risk = (45 + min(30, 2 * (run[i] - C["burst_min_txns"])) + (10 if len(others) >= 0.8 * len(sel) else 0)) * (1 - 0.6 * rec)
        out.append(dict(pattern_type="burst", accounts=[acct] + others, transactions=[str(x) for x in cx.ids[sel]],
                        risk_score=round(_clip(risk), 1), confidence=round(_clip(0.55 - 0.3 * rec + 0.02 * (run[i] - C["burst_min_txns"]), 0, 1), 2),
                        explanation=(f"Account {acct} made {int(run[i])} transfers to {len(others)} accounts within {C['burst_window_minutes']} minutes "
                                     f"(total ${cx.amt[sel].sum():,.0f})." + (" Repeats on a regular cadence (payroll-like); risk discounted." if rec >= 0.5 else "")),
                        details=dict(txn_count=int(run[i]), distinct_receivers=len(others), recurring_fraction=round(rec, 2), roles={acct: "source"},
                                     start=str(pd.to_datetime(cx.ts[sel].min(), unit="s")), end=str(pd.to_datetime(cx.ts[sel].max(), unit="s")))))
    return out


def detect_structuring(cx: _Ctx) -> list[dict]:
    thr, band = C["structuring_threshold_usd"], C["structuring_band"]
    mask = (cx.amt >= thr * (1 - band)) & (cx.amt < thr)
    pos = np.flatnonzero(mask)
    out = []
    groups = defaultdict(list)
    for p in pos:
        groups[cx.S[p]].append(p)
    for acct, ps in groups.items():
        ps = np.array(ps)
        t = cx.ts[ps]
        run = np.searchsorted(t, t + C["structuring_window_days"] * 86400, side="right") - np.arange(len(t))
        i = int(run.argmax())
        if run[i] < C["structuring_min_txns"]:
            continue
        sel = ps[i:i + run[i]]
        accts = [acct] + sorted(set(cx.R[sel]))
        out.append(dict(pattern_type="structuring", accounts=accts, transactions=[str(x) for x in cx.ids[sel]],
                        risk_score=round(_clip(50 + 5 * (run[i] - C["structuring_min_txns"]) + 10), 1),
                        confidence=round(_clip(0.55 + 0.06 * (run[i] - C["structuring_min_txns"]), 0, 1), 2),
                        explanation=(f"Account {acct} made {int(run[i])} transfers of ${thr * (1 - band):,.0f}-${thr:,.0f} within "
                                     f"{C['structuring_window_days']} days, each just under the ${thr:,.0f} reporting threshold."),
                        details=dict(txn_count=int(run[i]), total_usd=float(cx.amt[sel].sum()), roles={acct: "source"},
                                     start=str(pd.to_datetime(cx.ts[sel].min(), unit="s")), end=str(pd.to_datetime(cx.ts[sel].max(), unit="s")))))
    return out


def detect_all_patterns(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    cx = _Ctx(df)
    found = (detect_fans(cx, "fan_in") + detect_fans(cx, "fan_out") + detect_layering_and_cycles(cx)
             + detect_rapid(cx) + detect_bursts(cx) + detect_structuring(cx))
    counters: dict[str, int] = defaultdict(int)
    for p in sorted(found, key=lambda x: -x["risk_score"]):
        counters[p["pattern_type"]] += 1
        p["pattern_id"] = f"PAT-{p['pattern_type'].upper().replace('_', '')}-{counters[p['pattern_type']]:04d}"
        p["transaction_count"] = len(p["transactions"])
        p["total_amount_usd"] = float(df.set_index("transaction_id").loc[p["transactions"], "amount_usd"].sum())
    return sorted(found, key=lambda x: -x["risk_score"])
