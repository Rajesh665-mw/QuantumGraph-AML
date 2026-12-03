# QuantumGraph AML — Post-IBM Scientific Validation Audit & Final QA

**Audit Date:** 2026-12-03  
**Scope:** Independent verification of IBM HI-Small dataset counts, data leakage controls, evaluation splits, Qiskit circuit execution, pattern detector alignment, live dataset switching, resource footprint, and documentation accuracy.

---

## 1. Independent Dataset Statistics Verification (**VERIFIED**)

Recounted directly from raw source files using pure-Python `csv.reader` (independent of `pandas` / `ibm_loader.py`):

| Source File | Metric | Reported | Independent Recount | Status |
|---|---|---:|---:|---|
| `HI-Small_Trans.csv` | Total rows | `5,078,345` | `5,078,345` | **VERIFIED** |
| `HI-Small_Trans.csv` | Positives (`Is Laundering = 1`) | `5,177` | `5,177` | **VERIFIED** |
| `HI-Small_Trans.csv` | Negatives (`Is Laundering = 0`) | `5,073,168` | `5,073,168` | **VERIFIED** |
| `HI-Small_Trans.csv` | Original prevalence | `0.1019%` | `0.101943%` | **VERIFIED** |
| `HI-Small_Trans.csv` | Exact duplicate rows | `9` | `9` (all negative, `dup_pos=0`) | **VERIFIED** |
| `HI-Small_accounts.csv` | Account rows | `518,581` | `518,581` (`518,573` raw acct nums) | **VERIFIED** |
| `HI-Small_accounts.csv` | Unique `(Bank ID, Account)` pairs | `518,581` | `518,581` | **VERIFIED** |
| `HI-Small_Patterns.txt` | Laundering blocks / tx lines | `370` / `3,209` | `370` / `3,209` | **VERIFIED** |

**Important Temporal Regime Discovery (`HI-Small_Trans.csv` Daily Prevalence):**
- `2022/09/01` – `2022/09/10` contains `5,077,237` rows (`99.98%` of the dataset) at `0.0289%` – `0.2122%` daily prevalence.
- `2022/09/11` – `2022/09/18` contains only `1,108` rows, of which `655` are positives (`56.5%` – `72.7%` daily prevalence) because background normal traffic stops after Sept 10 while multi-day laundering chain tails continue.

---

## 2. Data Leakage Audit (**VERIFIED WITH DOCUMENTED CAVEATS**)

Inspected `backend/app/models/features.py`, `backend/app/services/ml_service.py`, `backend/app/quantum/qml.py`, and `backend/app/data/ibm_loader.py`:

| Leakage Pathway | Audit Finding | Status |
|---|---|---|
| Ground-truth labels in input features | `FEATURE_NAMES` (29 features) contains zero labels (`is_suspicious`, `injected_pattern`, `risk_score`). | **VERIFIED** |
| Target-derived pattern labels as inputs | Neither `HI-Small_Patterns.txt` nor `detect_all_patterns` outputs appear in `FEATURE_NAMES`. | **VERIFIED** |
| Scalers, `SelectKBest`, `PCA`, `MinMaxScaler` | Fitted exclusively on `Xfit` / `Ra` (training data) in `ml_service.py` and `qml.py`, then applied to test data. | **VERIFIED** |
| Resampling restricted to training | `_sample(Xtr, ytr, ...)` and `_sample(Xte, yte, ...)` sample independently from chronological train (`0..70%`) and test (`70%..100%`) splits. | **VERIFIED** |
| Cross-split future leakage | `FeatureSets` splits `train_df` and `test_df` chronologically **before** calling `build_features()`. No test transaction touches train features. | **VERIFIED** |
| Within-window lookahead (retrospective screening) | Inside a single window, `s_out_count`, `r_in_count`, and `hours_until_receiver_sends` (`merge_asof(..., direction="forward")`) look across the window. Explicitly documented as retrospective screening, not real-time streaming. | **PARTIALLY VERIFIED** *(documented limitation)* |
| Duplicate transactions crossing split | All `9` exact duplicate rows in `HI-Small_Trans.csv` sit `2` rows apart at identical timestamps (`0` crossed train/test in both `positive_preserving` and `stratified` splits). | **VERIFIED** *(in tested splits; `temporal_head` boundary not explicitly deduplicated)* |
| Related accounts across split | `6,416 / 24,904` (`25.8%`) test accounts in `positive_preserving` and `6,999 / 25,984` (`26.9%`) in `stratified` also appear in `train_df`, which is natural for a continuous payment network; zero future labels or statistics cross the split. | **VERIFIED** |

---

## 3. Evaluation Methodology & Confusion Matrices (**VERIFIED**)

### Why Prevalences Differ Across Experiments
1. **Original `HI-Small_Trans.csv` (`0.1019%`):** Natural class prevalence (`5,177 / 5,078,345`, `979.9 : 1` imbalance).
2. **`stratified` 50k Sample (`0.102%` overall / `0.193%` test):** Preserves natural prevalence (`51` positives total: `22` train, `29` test out of `15,000`). Represents realistic operational imbalance.
3. **`positive_preserving` 50k Sample (`10.354%` overall / `14.9%` test):** Retains all `5,177` positives plus `44,823` negatives. Because `655` tail positives occur on `Sept 11–18` (inside the chronological `30%` test slice), test prevalence rises to `14.9%`. **Must not be presented as operational production alert rates.**

### Full Classical Split Confusion Matrices (`35,000` Train / `15,000` Test)

**A. `stratified` Realistic Prevalence (`29` Test Positives, `14,971` Test Negatives, `0.193%` Prevalence):**
| Model | Thr | PR-AUC | ROC-AUC | Prec | Recall | F1 | FPR | TN | FP | FN | TP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Random Forest | 0.2763 | **0.009** | **0.839** | 0.000 | 0.000 | 0.000 | 0.0007 | 14,960 | 11 | 29 | 0 |
| Logistic Regression | 0.5379 | 0.007 | 0.780 | 0.008 | **0.655** | **0.016** | 0.1598 | 12,578 | 2,393 | 10 | 19 |
| Gradient Boosting | 0.8862 | 0.005 | 0.718 | 0.000 | 0.000 | 0.000 | 0.0088 | 14,839 | 132 | 29 | 0 |

**B. `positive_preserving` Enriched Sample (`2,235` Test Positives, `12,765` Test Negatives, `14.9%` Prevalence):**
| Model | Thr | PR-AUC | ROC-AUC | Prec | Recall | F1 | FPR | TN | FP | FN | TP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Gradient Boosting | 0.8542 | **0.357** | 0.820 | 0.248 | 0.013 | 0.025 | 0.0069 | 12,677 | 88 | 2,206 | 29 |
| Random Forest | 0.6899 | 0.336 | **0.823** | 0.000 | 0.000 | 0.000 | 0.0000 | 12,765 | 0 | 2,235 | 0 |
| Logistic Regression | 0.8341 | 0.280 | 0.718 | **0.267** | **0.113** | **0.159** | 0.0544 | 12,071 | 694 | 1,982 | 253 |

*Finding:* `best_f1_threshold` on `Xval` (which shares the `35k` train window's higher raw account counts) selects overly high thresholds (`0.69–0.89`) relative to `Xte`'s `15k` window, collapsing tree-model recall at threshold even though ranking (`ROC-AUC 0.78–0.84`) is solid.

---

## 4. Quantum Results Audit (**VERIFIED**)

- Verified in `backend/app/quantum/qml.py`:
  - **QSVM:** Executes `FidelityStatevectorKernel(feature_map=fm)` + `SVC(kernel="precomputed")` on exact CPU statevector simulation.
  - **VQC:** Executes `VQC` with `AerSampler(default_shots=256)` + `RealAmplitudes(reps=2)` + `COBYLA(maxiter=25)`.
  - **Hybrid:** Executes `AerSampler(default_shots=256)` on `fm + CX + measure_all()`, extracts $n$ `<Z_i>` + $(n-1)$ `<Z_i Z_{i+1}>` + Hamming density features, concatenates with $n$ PCA features, and trains `LogisticRegression`.
- **Fairness:** All 7 models in `QEXP-20261203-050729-F1D7` (`runtime=25.42s`, `test_pos=32`, `test_neg=48`, `4` qubits, `ZZFeatureMap`) ran on identical `Ra, ya, Rb, yb` records (`test_prevalence=40%` enriched subsample):
  - `Random Forest (4f)`: PR-AUC `0.842`, `TN=32 FP=16 FN=4 TP=28`
  - `Logistic Regression (4f)`: PR-AUC `0.829`, `TN=37 FP=11 FN=6 TP=26`
  - `Hybrid Quantum-Classical`: PR-AUC `0.788`, `TN=33 FP=15 FN=11 TP=21`
  - `Gradient Boosting (4f)`: PR-AUC `0.767`, `TN=24 FP=24 FN=2 TP=30`
  - `Classical SVM-RBF (4f)`: PR-AUC `0.644`, `TN=32 FP=16 FN=4 TP=28`
  - `Quantum Kernel SVM`: PR-AUC `0.484`, `TN=31 FP=17 FN=22 TP=10`
  - `Variational Quantum Classifier (VQC)`: PR-AUC `0.403`, `TN=27 FP=21 FN=23 TP=9`
- **No Quantum Advantage:** Classical baselines outperform standalone QSVM and VQC. Local CPU simulation only; no physical QPU executed.

---

## 5. Pattern Detector vs `HI-Small_Patterns.txt` Audit (**VERIFIED**)

On the `50k` `positive_preserving` sample (`5,177` positives, `3,209` transactions inside `370` IBM pattern blocks):
- Overall detector coverage across all `5,177` labelled positives: `1,572` detected transactions (`recall = 0.155`, `precision = 0.512`).
- Alignment by IBM topology (`HI-Small_Patterns.txt` -> our 7 detectors):
  - `IBM SCATTER-GATHER` (`626` txns): **48.9%** matched (`306` txns -> `fan_in` 206, `fan_out` 95, `rapid_movement` 4, `circular` 1)
  - `IBM FAN-IN` (`318` txns): **42.5%** matched (`135` txns -> `fan_in` 132, `rapid_movement` 2, `circular` 1)
  - `IBM GATHER-SCATTER` (`716` txns): **22.5%** matched (`161` txns -> `fan_in` 135, `rapid_movement` 27, `circular` 4)
  - `IBM RANDOM` (`191` txns): **11.0%** matched (`21` txns -> `layering` 15, `rapid_movement` 3, `circular` 3)
  - `IBM CYCLE` (`287` txns): **10.8%** matched (`31` txns -> `layering` 17, `circular` 10, `rapid_movement` 4)
  - `IBM FAN-OUT` (`342` txns): **6.1%** matched (`21` txns -> `fan_out` 16, `rapid_movement` 4, `circular` 1)
  - `IBM STACK` (`466` txns): **2.1%** matched (`10` txns -> `rapid_movement` 6, `circular` 4)
  - `IBM BIPARTITE` (`263` txns): **1.1%** matched (`3` txns -> `rapid_movement` 2, `fan_in` 1)
- **Why Coverage Is Partial (Non-1:1 Mapping):** IBM `FAN-IN`/`FAN-OUT`/`CYCLE` blocks span up to `4–10` days and `< 8` counterparties (while our `PATTERN_CFG` defaults require `>= 8` counterparties in `24–48h`, `>= $20k`, and amount retention `>= 0.70–0.80`), and `STACK`/`BIPARTITE`/`RANDOM` topologies have no 1:1 equivalent in the 7 synthetic-tuned detectors.

---

## 6. UI, Live Switching & Performance Audit
- **Stale-Metric Isolation (`synthetic -> ibm_aml -> synthetic`):** **VERIFIED** via live HTTP proxy (`http://127.0.0.1:5173`). Switching to IBM (`80.41s` first cached switch+ML train) clears synthetic ML/quantum caches (`Q status=idle`); switching back (`13.85s`) leaves `0` IBM records or quantum runs.
- **Browser Automation:** **NOT VERIFIED** (Chrome `DevToolsActivePort` not active on host). Covered via `npm run build` (`vite build` succeeded) + live HTTP checks across all 4 routes, exports (`pdf`/`md`/`json`), cancellation (`0.025s`), and error codes (`404`/`422`).
- **Performance & Resource Footprint:**
  - Peak loader RSS (streaming `5.07M` rows): `546.9 MB` (`106.32s` uncached, `0.71–0.72s` cached).
  - `AnalysisContext` on `50k` IBM rows (`70,582` accounts): `30.40s` (`stratified`) / `33.08s` (`positive_preserving`).
  - Graph queries (`overview` / `neighborhood`): `0.595s` / `0.688s`.
  - Quantum experiment (`4` qubits, `120/80`, `VQC maxiter=25`): `25.42s`; cancellation response: `0.025s`.
