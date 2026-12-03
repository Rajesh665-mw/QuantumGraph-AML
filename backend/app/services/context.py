"""Lazily-built, cached analysis context shared by every API route."""
from __future__ import annotations

import threading

import pandas as pd

from app.analysis.features import compute_account_features
from app.analysis.patterns import detect_all_patterns
from app.analysis.risk import RiskEngine
from app.data.providers import TransactionDataProvider, build_provider


class AnalysisContext:
    def __init__(self, provider: TransactionDataProvider):
        self.provider = provider
        self.df: pd.DataFrame = provider.load_transactions()
        self.stats = provider.get_dataset_statistics(self.df)
        self.acc = compute_account_features(self.df)
        self.patterns = detect_all_patterns(self.df)
        self.pattern_by_id = {p["pattern_id"]: p for p in self.patterns}
        self.risk = RiskEngine(self.df, self.acc, self.patterns)
        self.pos = pd.Series(range(len(self.df)), index=self.df["transaction_id"])
        samp = self.stats.get("sampling_report") or {}
        samp_tag = f":{samp.get('strategy', '')}:{samp.get('seed', '')}" if samp else ""
        self.fingerprint = f"{self.stats['mode']}:{len(self.df)}:{round(float(self.df.amount_usd.sum()), 2)}{samp_tag}"
        self.df["risk_score"] = self.risk.txn_score.to_numpy()
        from app.core.config import risk_level
        self.df["risk_level"] = self.df["risk_score"].map(risk_level)


class ContextManager:
    def __init__(self):
        self._lock = threading.RLock()
        self._ctx: AnalysisContext | None = None
        self._provider: TransactionDataProvider | None = None
        self.listeners = []  # callables run on reset (ML / quantum caches)

    def set_provider(self, provider: TransactionDataProvider | None) -> None:
        with self._lock:
            self._provider, self._ctx = provider, None
            for fn in self.listeners:
                fn()

    @property
    def provider(self) -> TransactionDataProvider:
        with self._lock:
            if self._provider is None:
                self._provider = build_provider()
            return self._provider

    def get(self) -> AnalysisContext:
        with self._lock:
            if self._ctx is None:
                self._ctx = AnalysisContext(self.provider)
            return self._ctx

    def reset(self) -> None:
        with self._lock:
            self._ctx = None
            for fn in self.listeners:
                fn()


manager = ContextManager()


def get_context() -> AnalysisContext:
    return manager.get()
