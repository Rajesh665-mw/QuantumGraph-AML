# IBM AML HI-Small Dataset Integration Report

**Project:** QuantumGraph AML — Hybrid Quantum-Classical Intelligence for Detecting Illicit Money Movement in High-Value Payment Networks  
**Challenge:** qBraid Quantum Hackathon · Challenge 3 (Northern Trust)  
**Date:** 2026-12-03

---

## 1. Dataset Files Discovered & Actual Sizes

| File | Exact Path | Size (Bytes) | Rows / Blocks | Status |
|---|---|---:|---:|---|
| Transactions | `datasets/ibm_aml/HI-Small_Trans.csv` | `475,664,283` | `5,078,345` rows | **VERIFIED** |
| Accounts | `datasets/ibm_aml/HI-Small_accounts.csv` | `34,053,187` | `518,581` rows (`518,573` raw acct nums; `166,207` entities) | **VERIFIED** |
| Patterns | `datasets/ibm_aml/HI-Small_Patterns.txt` | `323,844` | `370` laundering blocks (`3,209` tx lines) | **VERIFIED** |

---

## 2. Schema Findings, Duplicate Columns & Mappings

- **Duplicate Header Columns (`HI-Small_Trans.csv`):** Raw header contains `'Account'` twice (`['Timestamp', 'From Bank', 'Account', 'To Bank', 'Account', 'Amount Received', 'Receiving Currency', 'Amount Paid', 'Payment Currency', 'Payment Format', 'Is Laundering']`). `inspect_ibm_header()` (`backend/app/data/ibm_loader.py`) explicitly detects duplicate `'Account'` columns and assigns positional internal names (`source_account` at index `2`, `destination_account` at index `4`).
- **Cross-Bank Account Collisions (`HI-Small_accounts.csv`):** `8` raw `Account Number` values appear twice under different `Bank ID` and `Entity ID` records. Stripping leading zeros from `From Bank` / `To Bank` and forming `{bank_id}-{account}` yields `518,581` unique collision-free accounts matching `HI-Small_accounts.csv` (`0` unknown account references).
- **Currency Normalization:** IBM descriptive currency names (`US Dollar`, `Euro`, `Yen`, `Rupee`, `Yuan`, `Swiss Franc`, `UK Pound`, `Canadian Dollar`, `Australian Dollar`, `Mexican Peso`, `Brazil Real`, `Ruble`, `Saudi Riyal`, `Shekel`, `Bitcoin`) are mapped to ISO codes (`IBM_CURRENCY_TO_ISO` in `backend/app/core/config.py`) before `FX_TO_USD` multiplication.

---

## 3. Data Validation, Class Imbalance & Sampling Methodology

- **Streaming Validation (`chunk_size = 250,000`):** Examined all `5,078,345` rows in `106.32s` with `546.9 MB` peak RSS (`0` invalid rows, `0` nulls, `0` non-positive amounts, `0` invalid timestamps, `9` exact duplicate row hash hits, `72,170` cross-currency transactions).
- **Original Label Distribution:** `5,177` positives (`Is Laundering == 1`), `5,073,168` negatives (`Is Laundering == 0`), **`0.1019%` prevalence** (`979.9 : 1` imbalance ratio).
- **Sampling Strategies Implemented:**
  - `positive_preserving` (`50,000` default -> `5,177` positives + `44,823` negatives = `10.354%` sample prevalence) — **VERIFIED**
  - `stratified` (`50,000` -> `51` positives + `49,949` negatives = `0.102%` realistic prevalence) — **VERIFIED**
  - `temporal_head` & `negative_downsample` — **VERIFIED**
- **Artifact Caching:** Sampled & validated bundles cache to `backend/artifacts/ibm_cache_<hash>.joblib`, reducing subsequent dataset switches to `< 0.5s` for loading (`~40s` total context + pattern detection + ML training).

---

## 4. Component Integration Status

| Component | Status | Observed Results on IBM HI-Small (`50k` `positive_preserving` unless noted) |
|---|---|---|
| Chunked Loader & `IBMAmlDataProvider` | **FIXED AND VERIFIED** | Streams 5.07M rows in 106.32s (`546.9 MB` peak RSS); `SyntheticDataProvider` preserved untouched |
| Graph Construction (`Network Intelligence`) | **VERIFIED** | `70,582` accounts; bounded overview `178` nodes / `187` edges; 1-hop `70-100428660` `197` nodes / `196` edges |
| 7 Pattern Detectors | **FIXED AND VERIFIED** | All 7 fired (`144` patterns: `fan_in` 48, `rapid_movement` 46, `fan_out` 26, `layering` 11, `circular` 9, `structuring` 2, `burst` 2); fixed empty-df & tz-aware timestamp edge cases |
| Risk Analysis (`0–100` Rule-Based Engine) | **FIXED AND VERIFIED** | Fixed float-dtype `TypeError` on empty pattern dicts; Accounts: `65,922` LOW, `4,326` MEDIUM, `239` HIGH, `95` CRITICAL |
| Classical ML (Chronological 70/30 Split) | **VERIFIED** | `positive_preserving` (`14.9%` test prev.): GB PR-AUC `0.357` (ROC-AUC `0.820`), RF PR-AUC `0.336` (`0.823`), LR PR-AUC `0.280` (`0.718`). `stratified` (`0.193%` test prev.): RF PR-AUC `0.009` (`0.839`), LR PR-AUC `0.007` (Recall `0.655`), GB PR-AUC `0.005` |
| Quantum Lab (`QSVM`, `VQC`, `Hybrid`, 4 Baselines) | **VERIFIED** | `QEXP-20261203-050729-F1D7` (`120/80`, `4` qubits, `ZZFeatureMap`, `25.42s`): RF `0.842` > LR `0.829` > **Hybrid `0.788`** > GB `0.767` > SVM-RBF `0.644` > QSVM `0.484` > VQC `0.403`; cancel verified in `0.025s` |
| Subnetwork Quantum Analysis | **VERIFIED** | Top-12 subnetwork (`3,004` txns, `606` pos): SVM-RBF `0.926`, LR `0.919`, **Hybrid `0.917`**, QSVM `0.781` |
| Frontend Dataset Selector & Reports | **VERIFIED** | Live provider switcher in `SettingsDrawer.jsx`, auto-remount via `datasetKey` in `AppLayout.jsx`, audit metadata in PDF/MD/JSON reports |
| Live Browser Automation (DevTools) | **NOT VERIFIED** | Chrome `DevToolsActivePort` unavailable on host; verified via Vite production build (`npm run build`) + live HTTP proxy API suite |

---

## 5. Tests & Build Summary
- **Backend Pytest (`backend\.venv\Scripts\python.exe -m pytest -v`):** **34 passed, 0 failed** in `47.41s` (`tests/test_analysis.py`, `tests/test_api.py`, `tests/test_data.py`, `tests/test_ml_quantum.py`).
- **Frontend Production Build (`cd frontend && npm run build`):** Succeeded (`dist/assets/index-XDjPhWjA.js`, `2219` modules in `17.19s`).
- **Live Proxy API Switch Test (`http://127.0.0.1:5173`):** Switched live server to `ibm_aml` (`50,000` txns, `144` patterns, `ml_trained=True`), verified dashboard/graph/patterns/IBM ground-truth patterns/report generation (`INV-20261203-030529-2CA8`), and switched back cleanly to `synthetic`.

---

## 6. Known Issues & Deferred Work
- **Chronological Window-Scale Threshold Shift:** `FeatureSets` computes cumulative account activity independently on `train_df` (`70%`) and `test_df` (`30%`), causing tree thresholds tuned on `35k` train rows to under-recall (`0.000–0.013`) on `15k` test rows even with `ROC-AUC > 0.82`. Window-rate normalization and precision@k calibration are deferred to Stage 3.
- **Full 5.07M-Row In-Memory Graph:** Deferred; 16 GB RAM CPU constraints require bounded working samples (`10k–100k` rows) for interactive graph centrality and pattern DFS.
- **Raw Dataset Exclusion:** `.gitignore` explicitly excludes `datasets/ibm_aml/*.csv` and `datasets/ibm_aml/*.txt` so the 509 MB raw files are never committed to GitHub.
