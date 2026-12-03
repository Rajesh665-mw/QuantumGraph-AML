"""Explainable, rule-based risk engine (NOT a trained model).

Account risk = noisy-OR of component signals:  score = 100 * (1 - prod_i(1 - strength_i * value_i)),
where each value_i in [0,1] is computed from real features / detected patterns. Every component is reported,
so a score can always be traced back to what produced it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.analysis.features import rapid_forward_events
from app.core.config import PATTERN_CFG as C, risk_level

COMPONENTS = {  # key: (label, strength)
    "fan_in": ("Fan-in (many senders to one account)", 0.70),
    "fan_out": ("Fan-out (one account to many receivers)", 0.70),
    "layering": ("Layering through intermediaries", 0.70),
    "circularity": ("Circular fund flow", 0.75),
    "rapid_movement": ("Rapid movement of funds", 0.55),
    "structuring": ("Structuring below reporting threshold", 0.65),
    "frequency": ("Transaction frequency / bursts", 0.30),
    "flow_imbalance": ("Pass-through (in ~ out) behaviour", 0.30),
    "pattern_exposure": ("Share of activity inside flagged patterns", 0.35),
    "amount_anomaly": ("Unusually large amounts", 0.20),
    "counterparties": ("Unusually many counterparties", 0.12),
    "centrality": ("Network centrality", 0.12),
}


def _grade(pct: pd.Series, start: float) -> pd.Series:
    return ((pct - start) / (1 - start)).clip(0, 1)


class RiskEngine:
    def __init__(self, df: pd.DataFrame, acc: pd.DataFrame, patterns: list[dict]):
        self.df, self.acc, self.patterns = df, acc, patterns
        self.pat_by_acct: dict[str, list[dict]] = {}
        self.pat_by_txn: dict[str, list[dict]] = {}
        for p in patterns:
            for a in p["accounts"]:
                self.pat_by_acct.setdefault(a, []).append(p)
            for t in p["transactions"]:
                self.pat_by_txn.setdefault(t, []).append(p)
        self.pct = {c: acc[c].rank(pct=True) for c in ["velocity", "max_amount", "unique_counterparties", "pagerank", "betweenness"]}
        self.components = self._account_components()
        s = pd.Series(1.0, index=acc.index)
        for k, (_, strength) in COMPONENTS.items():
            s *= 1 - strength * self.components[k]
        self.account_score = (100 * (1 - s)).round(1)
        self.account_level = self.account_score.map(risk_level)
        self._rapid = rapid_forward_events(df)
        self.txn_score = self._txn_scores()

    # -- accounts ---------------------------------------------------------------------
    def _account_components(self) -> pd.DataFrame:
        acc, comp = self.acc, pd.DataFrame(0.0, index=self.acc.index, columns=list(COMPONENTS))
        role_w = {"fan_in": {"hub": 1.0}, "fan_out": {"hub": 1.0},
                  "layering": {"intermediary": 1.0, "origin": 0.6, "destination": 0.6},
                  "circular": {"cycle": 1.0}, "structuring": {"source": 1.0}, "rapid_movement": {"pass-through": 1.0},
                  "burst": {"source": 1.0}}
        key = {"fan_in": "fan_in", "fan_out": "fan_out", "layering": "layering", "circular": "circularity",
               "structuring": "structuring", "rapid_movement": "rapid_movement", "burst": "frequency"}
        for p in self.patterns:
            for a, role in p["details"].get("roles", {}).items():
                w = role_w[p["pattern_type"]].get(role, 0.5 if p["pattern_type"] == "structuring" else 0.0)
                if a in comp.index and w:
                    k = key[p["pattern_type"]]
                    comp.at[a, k] = max(comp.at[a, k], w * p["risk_score"] / 100)
        # pattern exposure: share of an account's txns that sit in flagged patterns
        flagged = {t for p in self.patterns if p["risk_score"] >= C["flagged_pattern_risk"] for t in p["transactions"]}
        m = self.df["transaction_id"].isin(flagged)
        cnt = pd.concat([self.df.loc[m, "sender_account"], self.df.loc[m, "receiver_account"]]).value_counts()
        comp["pattern_exposure"] = (cnt.reindex(comp.index).fillna(0) / acc.tx_count.clip(lower=1) * 2).clip(0, 1)
        # feature-based components
        comp["frequency"] = np.maximum(comp["frequency"], np.maximum(_grade(self.pct["velocity"], 0.9),
                                                                      ((acc.max_burst_1h - 5) / 10).clip(0, 1)))
        comp["rapid_movement"] = np.maximum(comp["rapid_movement"], (acc.rapid_events / 3).clip(0, 1))
        comp["flow_imbalance"] = (acc.pass_through * (np.minimum(acc.in_count, acc.out_count) / 3).clip(0, 1)).where(acc.pass_through > 0.8, 0.0)
        comp["amount_anomaly"] = _grade(self.pct["max_amount"], 0.9)
        comp["counterparties"] = _grade(self.pct["unique_counterparties"], 0.9)
        comp["centrality"] = _grade(np.maximum(self.pct["pagerank"], self.pct["betweenness"]), 0.95)
        return comp

    def account_detail(self, account_id: str) -> dict:
        row, comp = self.acc.loc[account_id], self.components.loc[account_id]
        comps = [dict(key=k, label=lab, value=round(float(comp[k]), 3), strength=s, contribution=round(float(s * comp[k] * 100), 1))
                 for k, (lab, s) in COMPONENTS.items()]
        comps.sort(key=lambda c: -c["contribution"])
        pats = sorted(self.pat_by_acct.get(account_id, []), key=lambda p: -p["risk_score"])
        reasons = []
        for p in pats[:4]:
            if p["risk_score"] >= 40:
                reasons.append(dict(source=f"pattern:{p['pattern_type']}", text=p["explanation"], pattern_id=p["pattern_id"]))
        pc = self.pct
        if comp["frequency"] >= 0.4:
            reasons.append(dict(source="feature:frequency", text=f"Unusually high activity: {row.velocity:.1f} transactions/day "
                                f"(top {max(1, round(100 * (1 - pc['velocity'][account_id])))}% of accounts), up to {int(row.max_burst_1h)} within one hour."))
        if comp["flow_imbalance"] >= 0.4:
            reasons.append(dict(source="feature:pass_through", text=f"Passes on {row.pass_through:.0%} of the value it receives (in ${row.total_in:,.0f}, out ${row.total_out:,.0f}) - typical of an intermediary."))
        if comp["pattern_exposure"] >= 0.4:
            reasons.append(dict(source="feature:exposure", text=f"{comp['pattern_exposure'] / 2:.0%} of this account's transactions belong to flagged suspicious patterns."))
        if comp["amount_anomaly"] >= 0.5:
            reasons.append(dict(source="feature:amount", text=f"Largest single transfer ${row.max_amount:,.0f} is in the top {max(1, round(100 * (1 - pc['max_amount'][account_id])))}% of accounts."))
        if comp["counterparties"] >= 0.5:
            reasons.append(dict(source="feature:counterparties", text=f"Transacts with {int(row.unique_counterparties)} distinct counterparties (top {max(1, round(100 * (1 - pc['unique_counterparties'][account_id])))}%)."))
        score = float(self.account_score[account_id])
        return dict(account_id=account_id, risk_score=score, risk_level=risk_level(score), components=comps, reasons=reasons,
                    patterns=[dict(pattern_id=p["pattern_id"], pattern_type=p["pattern_type"], risk_score=p["risk_score"],
                                   confidence=p["confidence"], explanation=p["explanation"]) for p in pats[:8]])

    # -- transactions -----------------------------------------------------------------
    def _txn_scores(self) -> pd.Series:
        df = self.df
        pat_map = {t: max(p["risk_score"] for p in ps) for t, ps in self.pat_by_txn.items()}
        pat = (pd.Series(pat_map, dtype=float).reindex(df.transaction_id).fillna(0.0).to_numpy(dtype=float)) / 100.0
        acct = np.maximum(
            df.sender_account.map(self.account_score).fillna(0.0).to_numpy(dtype=float),
            df.receiver_account.map(self.account_score).fillna(0.0).to_numpy(dtype=float),
        ) / 100.0
        med = df.groupby("sender_account")["amount_usd"].transform("median")
        amt = (np.log10(df.amount_usd / med.clip(lower=1)) / 1.5).clip(0, 1).to_numpy(dtype=float)
        rapid_pos = {p for e in self._rapid for p in [e["in_pos"], *e["out_pos"]]}
        rapid = np.zeros(len(df), dtype=float)
        if rapid_pos:
            rapid[list(rapid_pos)] = 1.0
        self._txn_parts = dict(pattern=pat, account=acct, amount=amt, rapid=rapid)
        s = 1 - (1 - 0.85 * pat) * (1 - 0.35 * acct) * (1 - 0.2 * amt) * (1 - 0.35 * rapid)
        return pd.Series(np.round(100 * s, 1), index=df.transaction_id)

    def txn_detail(self, tx_id: str, pos: int) -> dict:
        parts = {k: float(v[pos]) for k, v in self._txn_parts.items()}
        labels = {"pattern": ("Part of a detected suspicious pattern", 0.85), "account": ("Risk of the sender / receiver account", 0.35),
                  "amount": ("Amount vs sender's typical amount", 0.2), "rapid": ("Rapid forwarding of received funds", 0.35)}
        comps = [dict(key=k, label=labels[k][0], value=round(v, 3), strength=labels[k][1], contribution=round(labels[k][1] * v * 100, 1)) for k, v in parts.items()]
        score = float(self.txn_score.iloc[pos])
        return dict(transaction_id=tx_id, risk_score=score, risk_level=risk_level(score), components=sorted(comps, key=lambda c: -c["contribution"]))
