"""Dataset abstraction layer. The rest of the app only ever sees normalised data from a provider."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd

from app.core.config import settings
from app.data.generator import generate_transactions
from app.data.ibm_loader import load_ibm_dataset
from app.schemas.transaction import normalize_transactions


class TransactionDataProvider(ABC):
    mode: str = "base"
    label: str = "Dataset"
    is_synthetic: bool = False
    warning: str | None = None

    @abstractmethod
    def load_transactions(self) -> pd.DataFrame:
        """Return transactions in the standard schema (see app.schemas.transaction)."""

    def get_accounts(self, transactions: pd.DataFrame | None = None) -> pd.DataFrame:
        df = self.load_transactions() if transactions is None else transactions
        a = pd.concat([df[["sender_account", "sender_bank"]].set_axis(["account_id", "bank"], axis=1),
                       df[["receiver_account", "receiver_bank"]].set_axis(["account_id", "bank"], axis=1)])
        return a.drop_duplicates("account_id").sort_values("account_id").reset_index(drop=True)

    def get_validation_report(self) -> dict | None:
        return None

    def get_sampling_report(self) -> dict | None:
        return None

    def get_ground_truth_patterns(self) -> list[dict]:
        return []

    def get_dataset_statistics(self, transactions: pd.DataFrame | None = None) -> dict:
        df = self.load_transactions() if transactions is None else transactions
        n_tx = int(len(df))
        n_pos = int(df.is_suspicious.sum())
        n_neg = int(n_tx - n_pos)
        return {
            "mode": self.mode,
            "label": self.label,
            "is_synthetic": self.is_synthetic,
            "warning": self.warning,
            "n_transactions": n_tx,
            "n_accounts": int(pd.concat([df.sender_account, df.receiver_account]).nunique()) if n_tx else 0,
            "n_banks": int(pd.concat([df.sender_bank, df.receiver_bank]).nunique()) if n_tx else 0,
            "n_suspicious": n_pos,
            "n_negative": n_neg,
            "prevalence": round(n_pos / max(n_tx, 1), 6),
            "imbalance_ratio": round(n_neg / max(n_pos, 1), 1) if n_pos else None,
            "date_start": df.timestamp.min().isoformat() if n_tx else None,
            "date_end": df.timestamp.max().isoformat() if n_tx else None,
            "currencies": sorted(df.currency.unique().tolist()) if n_tx else [],
            "payment_methods": sorted(df.payment_method.unique().tolist()) if n_tx else [],
            "validation_report": self.get_validation_report(),
            "sampling_report": self.get_sampling_report(),
        }


class SyntheticDataProvider(TransactionDataProvider):
    mode = "synthetic"
    label = "Synthetic Demo Dataset"
    is_synthetic = True
    warning = "Demonstration data - not real financial transactions"

    def __init__(self, path: str | Path | None = None, n_transactions: int | None = None,
                 n_accounts: int | None = None, seed: int | None = None):
        self.path = settings.resolve(str(path or settings.dataset_path))
        self.n_transactions = n_transactions or settings.synthetic_transactions
        self.n_accounts = n_accounts or settings.synthetic_accounts
        self.seed = settings.random_seed if seed is None else seed

    def regenerate(self, seed: int | None = None, n_transactions: int | None = None, n_accounts: int | None = None) -> Path:
        self.seed = self.seed if seed is None else seed
        self.n_transactions = n_transactions or self.n_transactions
        self.n_accounts = n_accounts or self.n_accounts
        self.path.parent.mkdir(parents=True, exist_ok=True)
        generate_transactions(self.n_transactions, self.n_accounts, self.seed).to_csv(self.path, index=False)
        return self.path

    def load_transactions(self) -> pd.DataFrame:
        if not self.path.exists():
            self.regenerate()
        return normalize_transactions(pd.read_csv(self.path))


class IBMAmlDataProvider(TransactionDataProvider):
    """Streaming, validated provider for the IBM AML HI-Small dataset.

    Reads HI-Small_Trans.csv in bounded chunks, resolves duplicate 'Account' columns
    explicitly, normalizes descriptive currency names to ISO codes, joins optional
    bank names from HI-Small_accounts.csv, and applies documented sampling.
    """
    mode = "ibm_aml"
    label = "IBM AML HI-Small"
    is_synthetic = False
    warning = None

    def __init__(
        self,
        path: str | Path | None = None,
        accounts_path: str | Path | None = None,
        patterns_path: str | Path | None = None,
        sample_size: int | None = None,
        sampling_strategy: str | None = None,
        neg_pos_ratio: int | None = None,
        chunk_size: int | None = None,
        seed: int | None = None,
        max_rows: int | None = None,
    ):
        custom_path = path is not None
        self.path = settings.resolve(str(path or settings.ibm_aml_path))
        self.accounts_path = settings.resolve(str(accounts_path)) if accounts_path else (None if custom_path else settings.resolve(settings.ibm_accounts_path))
        self.patterns_path = settings.resolve(str(patterns_path)) if patterns_path else (None if custom_path else settings.resolve(settings.ibm_patterns_path))
        self.sample_size = int(sample_size or max_rows or settings.ibm_sample_size)
        self.sampling_strategy = (sampling_strategy or settings.ibm_sampling_strategy).lower()
        self.neg_pos_ratio = int(neg_pos_ratio or settings.ibm_neg_pos_ratio)
        self.chunk_size = int(chunk_size or settings.ibm_chunk_size)
        self.seed = settings.random_seed if seed is None else int(seed)
        self._bundle: dict | None = None

    def _ensure_loaded(self) -> dict:
        if self._bundle is None:
            self._bundle = load_ibm_dataset(
                trans_path=self.path,
                accounts_path=self.accounts_path,
                patterns_path=self.patterns_path,
                sample_size=self.sample_size,
                sampling_strategy=self.sampling_strategy,
                neg_pos_ratio=self.neg_pos_ratio,
                chunk_size=self.chunk_size,
                seed=self.seed,
                use_cache=True,
            )
        return self._bundle

    def load_transactions(self) -> pd.DataFrame:
        return self._ensure_loaded()["df"]

    def get_validation_report(self) -> dict | None:
        return self._ensure_loaded()["validation_report"]

    def get_sampling_report(self) -> dict | None:
        return self._ensure_loaded()["sampling_report"]

    def get_ground_truth_patterns(self) -> list[dict]:
        return self._ensure_loaded()["ibm_patterns"]


def build_provider(mode: str | None = None, **kwargs) -> TransactionDataProvider:
    mode = (mode or settings.dataset_mode).lower()
    if mode == "synthetic":
        return SyntheticDataProvider(**{k: v for k, v in kwargs.items() if k in {"path", "n_transactions", "n_accounts", "seed"} and v is not None})
    if mode == "ibm_aml":
        return IBMAmlDataProvider(**{k: v for k, v in kwargs.items() if v is not None})
    raise ValueError(f"Unknown DATASET_MODE '{mode}' (expected 'synthetic' or 'ibm_aml')")
