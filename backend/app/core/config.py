"""Centralised configuration. Everything dataset-specific is switched here (or via .env)."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT / ".env"), str(BACKEND / ".env")), extra="ignore"
    )

    dataset_mode: str = "ibm_aml" if (ROOT / "datasets/ibm_aml/HI-Small_Trans.csv").exists() else "synthetic"  # synthetic | ibm_aml
    dataset_path: str = "datasets/placeholder/synthetic_transactions.csv"
    ibm_aml_path: str = "datasets/ibm_aml/HI-Small_Trans.csv"
    ibm_accounts_path: str = "datasets/ibm_aml/HI-Small_accounts.csv"
    ibm_patterns_path: str = "datasets/ibm_aml/HI-Small_Patterns.txt"
    ibm_aml_max_rows: int = 200_000  # safety cap when reading un-sampled or temporal subsets
    ibm_chunk_size: int = 250_000
    ibm_sample_size: int = 50_000
    ibm_sampling_strategy: str = "positive_preserving"  # positive_preserving | stratified | temporal_head | negative_downsample
    ibm_neg_pos_ratio: int = 20
    synthetic_transactions: int = 10_000
    synthetic_accounts: int = 800
    random_seed: int = 42
    artifacts_dir: str = "backend/artifacts"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    def resolve(self, p: str) -> Path:
        path = Path(p)
        return path if path.is_absolute() else ROOT / path

    @property
    def artifacts_path(self) -> Path:
        p = self.resolve(self.artifacts_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()

# Mapping from IBM AML descriptive currency strings to ISO codes
IBM_CURRENCY_TO_ISO = {
    "US Dollar": "USD",
    "Euro": "EUR",
    "UK Pound": "GBP",
    "Rupee": "INR",
    "Yen": "JPY",
    "Canadian Dollar": "CAD",
    "Swiss Franc": "CHF",
    "Australian Dollar": "AUD",
    "Yuan": "CNY",
    "Mexican Peso": "MXN",
    "Brazil Real": "BRL",
    "Ruble": "RUB",
    "Saudi Riyal": "SAR",
    "Shekel": "ILS",
    "Bitcoin": "BTC",
}

# Indicative FX table (USD per 1 unit). Demo-grade, NOT market data.
FX_TO_USD = {
    "USD": 1.0, "EUR": 1.08, "GBP": 1.27, "INR": 0.012, "JPY": 0.0067,
    "CAD": 0.74, "CHF": 1.12, "AUD": 0.66, "CNY": 0.14, "MXN": 0.055,
    "BRL": 0.19, "RUB": 0.011, "SAR": 0.27, "ILS": 0.27, "BTC": 60000.0,
}

RISK_LEVELS = [(75, "CRITICAL"), (50, "HIGH"), (25, "MEDIUM"), (0, "LOW")]


def risk_level(score: float) -> str:
    for threshold, name in RISK_LEVELS:
        if score >= threshold:
            return name
    return "LOW"


# Pattern-detector parameters. Tunable; documented in docs/ARCHITECTURE.md.
PATTERN_CFG = {
    "fan_window_hours": 48,
    "fan_min_counterparties": 8,
    "fan_min_total_usd": 20_000,
    "fan_min_median_usd": 500,
    "fan_out_window_hours": 24,
    "layer_hop_window_hours": 6,
    "layer_min_hops": 3,
    "layer_max_hops": 7,
    "layer_min_ratio": 0.80,
    "cycle_hop_window_hours": 48,
    "cycle_min_len": 3,
    "cycle_max_len": 7,
    "cycle_min_ratio": 0.70,
    "rapid_window_hours": 2,
    "rapid_min_fraction": 0.80,
    "rapid_min_amount_usd": 1_000,
    "rapid_min_events": 2,
    "burst_window_minutes": 60,
    "burst_min_txns": 15,
    "structuring_threshold_usd": 10_000,
    "structuring_band": 0.10,
    "structuring_window_days": 7,
    "structuring_min_txns": 5,
    "recurring_gap_days": 5,
    "flagged_pattern_risk": 50,
}
