"""Pydantic request/response schemas. These are dataset-agnostic: the UI depends on them, not on any CSV layout."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TransactionOut(BaseModel):
    transaction_id: str
    timestamp: str
    sender_account: str
    receiver_account: str
    amount: float
    currency: str
    amount_usd: float
    payment_method: str
    is_suspicious: int
    status: Literal["Suspicious", "Normal"]
    risk_score: float
    risk_level: str
    sender_bank: str | None = None
    receiver_bank: str | None = None


class Page(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class TransactionPage(Page):
    items: list[TransactionOut]


class AccountOut(BaseModel):
    account_id: str
    bank: str
    tx_count: int
    in_count: int
    out_count: int
    total_in_usd: float
    total_out_usd: float
    unique_counterparties: int
    suspicious_count: int
    risk_score: float
    risk_level: str


class AccountPage(Page):
    items: list[AccountOut]


class MLTrainRequest(BaseModel):
    seed: int = 42
    test_fraction: float = Field(0.3, ge=0.1, le=0.5)


class QuantumRunRequest(BaseModel):
    n_qubits: int = 4
    top_k_features: int = 12
    train_size: int = 120
    test_size: int = 80
    positive_fraction: float = 0.4
    feature_map: Literal["zz", "z", "angle"] = "zz"
    fm_reps: int = 2
    optimizer: Literal["cobyla", "spsa"] = "cobyla"
    run_vqc: bool = True
    ansatz_reps: int = 2
    vqc_maxiter: int = 35
    shots: int = 256
    seed: int = 42


class SubnetworkQuantumRequest(BaseModel):
    account_ids: list[str] = Field(default_factory=list, max_length=80)
    transaction_ids: list[str] = Field(default_factory=list, max_length=250)
    n_qubits: int = Field(3, ge=2, le=5)
    feature_map: Literal["zz", "z", "angle"] = "zz"
    seed: int = 42


class TargetQuantumRequest(BaseModel):
    target_type: Literal["account", "transaction"]
    target_id: str
    n_qubits: int = Field(4, ge=2, le=5)
    feature_map: Literal["zz", "z", "angle"] = "zz"
    seed: int = 42


class ReportRequest(BaseModel):
    target_type: Literal["account", "transaction"]
    target_id: str


class RegenerateRequest(BaseModel):
    seed: int = 42
    n_transactions: int = Field(10_000, ge=1000, le=100_000)
    n_accounts: int = Field(800, ge=100, le=5000)


class DatasetSwitchRequest(BaseModel):
    mode: Literal["synthetic", "ibm_aml"]
    sample_size: int = Field(50_000, ge=2000, le=200_000)
    sampling_strategy: Literal["positive_preserving", "stratified", "temporal_head", "negative_downsample"] = "positive_preserving"
    neg_pos_ratio: int = Field(20, ge=1, le=200)
    seed: int = 42
