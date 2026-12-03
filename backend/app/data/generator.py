"""Controlled synthetic transaction generator (DEMO ONLY - not real financial data).

Normal behaviour (payroll, rent, merchant spend, peer payments, B2B invoices) is mixed with
injected laundering-like patterns that carry ground-truth labels. Includes hard negatives
(payroll batches, busy merchants, legit pass-through businesses) so detectors are not trivially perfect.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from app.core.config import FX_TO_USD

BANKS = ["Northbridge Bank", "Harbor Trust", "Meridian Savings", "Crestline Bank", "Atlas Commercial",
         "Summit Federal", "Orion Credit Union", "Bluepeak Bank", "Granite National", "Vantage Bank",
         "Silverline Bank", "Corvus Financial"]
CURRENCIES = ["USD", "EUR", "GBP", "INR", "JPY", "CAD", "CHF", "AUD"]
CUR_W = np.array([0.52, 0.16, 0.08, 0.08, 0.04, 0.05, 0.03, 0.04])
HOUR_W = np.array([1, 1, 1, 1, 1, 2, 4, 8, 12, 14, 14, 13, 13, 13, 13, 12, 11, 9, 7, 5, 4, 3, 2, 1], float)
HOUR_W /= HOUR_W.sum()


class _Gen:
    def __init__(self, n_tx: int, n_acc: int, seed: int, start: str, days: int):
        self.rng = np.random.default_rng(seed)
        self.n_tx, self.days = n_tx, days
        self.t0 = datetime.fromisoformat(start)
        self.accounts = [f"ACC{i:04d}" for i in range(1, n_acc + 1)]
        self.bank = {a: BANKS[int(self.rng.integers(len(BANKS)))] for a in self.accounts}
        self.cur = {a: CURRENCIES[int(self.rng.choice(len(CURRENCIES), p=CUR_W))] for a in self.accounts}
        self.rows: list[dict] = []
        shuffled = list(self.rng.permutation(self.accounts))
        n_emp = max(3, int(round(10 * n_acc / 800)))
        n_mer = max(8, int(round(0.08 * n_acc)))
        self.employers = shuffled[:n_emp]
        self.merchants = shuffled[n_emp:n_emp + n_mer]
        self.individuals = shuffled[n_emp + n_mer:]
        act = self.rng.lognormal(0, 0.9, len(self.individuals))
        self.act_p = act / act.sum()
        self.contacts = {a: list(self.rng.choice(self.individuals, int(self.rng.integers(2, 7)), replace=False))
                         for a in self.individuals}

    # -- helpers ------------------------------------------------------------------
    def pick(self, k: int, exclude=()) -> list[str]:
        pool = [a for a in self.accounts if a not in set(exclude)]
        return list(self.rng.choice(pool, size=k, replace=False))

    def rand_time(self, lo_day=0.5, hi_day=None) -> datetime:
        hi_day = hi_day or (self.days - 3)
        day = float(self.rng.uniform(lo_day, hi_day))
        hour = int(self.rng.choice(24, p=HOUR_W))
        return self.t0 + timedelta(days=int(day), hours=hour, minutes=int(self.rng.integers(60)))

    def add(self, ts, s, r, usd, label=0, pattern="", method="ACH", cur=None):
        cur = cur or self.cur[s]
        native = usd / FX_TO_USD[cur]
        self.rows.append(dict(
            timestamp=ts, sender_account=s, receiver_account=r,
            amount=round(native, 0 if cur == "JPY" else 2), currency=cur, payment_method=method,
            is_suspicious=int(label), sender_bank=self.bank[s], receiver_bank=self.bank[r],
            injected_pattern=pattern))

    # -- suspicious patterns ------------------------------------------------------
    def fan_in(self):
        tgt = self.pick(1)[0]
        senders = self.pick(int(self.rng.integers(9, 19)), [tgt])
        base, tot = self.rand_time(), 0.0
        for s in senders:
            usd = float(self.rng.uniform(1500, 9500)); tot += usd
            self.add(base + timedelta(minutes=int(self.rng.integers(0, 36 * 60))), s, tgt, usd, 1, "fan_in",
                     str(self.rng.choice(["Wire", "ACH", "Cash"])))
        self.add(base + timedelta(hours=int(self.rng.integers(38, 56))), tgt, self.pick(1, [tgt] + senders)[0],
                 tot * 0.93, 1, "fan_in", "Wire")

    def fan_out(self):
        src, origin = self.pick(2)
        recv = self.pick(int(self.rng.integers(9, 19)), [src])
        base, lump = self.rand_time(), float(self.rng.uniform(60_000, 180_000))
        self.add(base, origin, src, lump, 1, "fan_out", "Wire")
        for r in recv:
            self.add(base + timedelta(minutes=int(self.rng.integers(30, 600))), src, r,
                     lump / len(recv) * float(self.rng.uniform(0.8, 1.1)) * 0.95, 1, "fan_out",
                     str(self.rng.choice(["Wire", "ACH", "Bitcoin"])))

    def layering(self):
        chain = self.pick(int(self.rng.integers(5, 8)))
        t, amt = self.rand_time(), float(self.rng.uniform(40_000, 250_000))
        for a, b in zip(chain[:-1], chain[1:]):
            self.add(t, a, b, amt, 1, "layering", "Wire", cur=str(self.rng.choice(["USD", "EUR", "GBP"])))
            t += timedelta(minutes=int(self.rng.integers(10, 150)))
            amt *= float(self.rng.uniform(0.95, 0.995))

    def circular(self):
        ring = self.pick(int(self.rng.integers(3, 7)))
        t, amt = self.rand_time(), float(self.rng.uniform(20_000, 120_000))
        for a, b in zip(ring, ring[1:] + ring[:1]):
            self.add(t, a, b, amt, 1, "circular", "Wire")
            t += timedelta(hours=int(self.rng.integers(1, 20)))
            amt *= float(self.rng.uniform(0.93, 0.99))

    def rapid(self):
        mule = self.pick(1)[0]
        t = self.rand_time(1, self.days - 8)
        for _ in range(int(self.rng.integers(3, 6))):
            src, dst = self.pick(2, [mule])
            usd = float(self.rng.uniform(3_000, 15_000))
            self.add(t, src, mule, usd, 1, "rapid", "Wire")
            self.add(t + timedelta(minutes=int(self.rng.integers(4, 35))), mule, dst,
                     usd * float(self.rng.uniform(0.92, 0.99)), 1, "rapid", "Wire")
            t += timedelta(hours=int(self.rng.integers(6, 30)))

    def structuring(self):
        s, r = self.pick(2)
        t = self.rand_time(1, self.days - 8)
        for _ in range(int(self.rng.integers(6, 13))):
            self.add(t, s, r, float(self.rng.uniform(9000, 9990)), 1, "structuring",
                     str(self.rng.choice(["Cash", "ACH"])), cur="USD")
            t += timedelta(hours=int(self.rng.integers(4, 22)))

    def burst(self):
        s = self.pick(1)[0]
        base = self.rand_time()
        for r in self.pick(int(self.rng.integers(18, 36)), [s]):
            self.add(base + timedelta(minutes=int(self.rng.integers(0, 50))), s, r,
                     float(self.rng.uniform(40, 900)), 1, "burst", str(self.rng.choice(["Credit Card", "ACH"])))

    # -- normal behaviour ---------------------------------------------------------
    def payroll(self):
        staff = {e: list(self.rng.choice(self.individuals, int(self.rng.integers(10, 17)), replace=False))
                 for e in self.employers}
        for day in range(3, self.days, 14):
            for e, emps in staff.items():
                base = self.t0 + timedelta(days=day, hours=8, minutes=int(self.rng.integers(0, 30)))
                for emp in emps:
                    self.add(base + timedelta(minutes=int(self.rng.integers(0, 110))), e, emp,
                             float(self.rng.uniform(1800, 5500)), 0, "", "ACH")

    def rent(self):
        landlords = self.pick(max(5, len(self.individuals) // 25))
        for m in range(0, self.days, 30):
            for tenant in self.rng.choice(self.individuals, max(10, len(self.individuals) // 6), replace=False):
                ll = landlords[int(self.rng.integers(len(landlords)))]
                if ll != tenant:
                    self.add(self.t0 + timedelta(days=m + int(self.rng.integers(0, 3)), hours=int(self.rng.integers(8, 20)),
                                                 minutes=int(self.rng.integers(60))), tenant, ll,
                             float(self.rng.uniform(900, 2800)), 0, "", str(self.rng.choice(["ACH", "Cheque"])))

    def b2b(self):
        for _ in range(max(10, self.n_tx // 70)):
            e, m = self.rng.choice(self.employers), self.rng.choice(self.merchants)
            self.add(self.rand_time(0, self.days), e, m, float(self.rng.uniform(5_000, 60_000)), 0, "", "Wire")
        for _ in range(max(2, self.n_tx // 700)):   # legit pass-through business (days apart, ratio ~0.8)
            c, b, s = self.pick(3)
            t, amt = self.rand_time(0, self.days - 6), float(self.rng.uniform(10_000, 70_000))
            self.add(t, c, b, amt, 0, "", "Wire")
            self.add(t + timedelta(days=int(self.rng.integers(2, 5))), b, s, amt * float(self.rng.uniform(0.7, 0.85)), 0, "", "Wire")
        for _ in range(max(3, self.n_tx // 400)):   # occasional large legitimate transfer
            s, r = self.pick(2)
            self.add(self.rand_time(0, self.days), s, r, float(self.rng.uniform(100_000, 450_000)), 0, "", "Wire")

    def fill(self, target: int):
        need = max(0, target - len(self.rows))
        n_merch, n_p2p = int(need * 0.5), need - int(need * 0.5)
        zipf = 1 / np.arange(1, len(self.merchants) + 1) ** 1.1
        zipf /= zipf.sum()
        for s, m in zip(self.rng.choice(self.individuals, n_merch, p=self.act_p),
                        self.rng.choice(self.merchants, n_merch, p=zipf)):
            self.add(self.rand_time(0, self.days), s, m, float(np.clip(self.rng.lognormal(np.log(35), 0.9), 2, 1500)),
                     0, "", str(self.rng.choice(["Credit Card", "ACH"], p=[0.85, 0.15])))
        for s in self.rng.choice(self.individuals, n_p2p, p=self.act_p):
            r = self.contacts[s][int(self.rng.integers(len(self.contacts[s])))]
            self.add(self.rand_time(0, self.days), s, r, float(np.clip(self.rng.lognormal(np.log(70), 1.0), 5, 5000)),
                     0, "", str(self.rng.choice(["ACH", "Wire", "Cheque", "Cash"], p=[0.55, 0.12, 0.18, 0.15])))


def generate_transactions(n_transactions: int = 10_000, n_accounts: int = 800, seed: int = 42,
                          start: str = "2026-01-01", days: int = 42) -> pd.DataFrame:
    g = _Gen(n_transactions, n_accounts, seed, start, days)
    scale = n_transactions / 10_000
    plan = [(g.fan_in, 12), (g.fan_out, 12), (g.layering, 14), (g.circular, 12),
            (g.rapid, 12), (g.structuring, 10), (g.burst, 8)]
    for fn, base in plan:
        for _ in range(max(2, round(base * scale))):
            fn()
    g.payroll(); g.rent(); g.b2b()
    g.fill(n_transactions)
    df = pd.DataFrame(g.rows).sort_values("timestamp", kind="stable").reset_index(drop=True)
    df.insert(0, "transaction_id", [f"TX{i:06d}" for i in range(1, len(df) + 1)])
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%S")
    return df
