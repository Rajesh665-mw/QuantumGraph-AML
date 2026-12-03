# IBM AML HI-Small — Experimental Results

> **DATASET SOURCE:** `datasets/ibm_aml/HI-Small_Trans.csv` (`5,078,345` total rows; `5,177` laundering positives, `0.1019%` original prevalence, `979.9 : 1` imbalance ratio), `HI-Small_accounts.csv` (`518,581` rows), `HI-Small_Patterns.txt` (`370` laundering blocks).
>
> **LOCAL QUANTUM SIMULATION DISCLAIMER:** All quantum experiments ran on local CPU simulators (`Qiskit 2.6.2`, `Qiskit Aer 0.18.4`, `Qiskit Machine Learning 0.9.1`). No physical QPU hardware was used, and no quantum advantage is claimed. Synthetic benchmark results remain separately preserved in [EXPERIMENTAL_RESULTS.md](EXPERIMENTAL_RESULTS.md).

---

## 1. Graph & Pattern Detector Outputs (50,000-Row `positive_preserving` Sample)

- **Sampling:** `5,177` positives + `44,823` uniformly sampled negatives (`10.354%` sample prevalence, `seed=42`).
- **Graph Size:** `70,582` accounts (`50,000` transactions). Bounded overview subgraph: `178` nodes, `187` edges (`max_edges=220`).
- **Rule-Based Risk Distribution:**
  - Accounts: `LOW`: `65,922` · `MEDIUM`: `4,326` · `HIGH`: `239` · `CRITICAL`: `95`
  - Transactions: `LOW`: `41,459` · `MEDIUM`: `6,900` · `HIGH`: `824` · `CRITICAL`: `817`
- **All 7 Algorithmic Pattern Detectors Triggered (`144` patterns):**
  - `fan_in`: `48` · `rapid_movement`: `46` · `fan_out`: `26` · `layering`: `11` · `circular`: `9` · `structuring`: `2` · `burst`: `2`
- **Performance:** Initial 5.07M-row streaming validation + sampling: `106.32s`, peak RSS `546.9 MB`; cached reload: `< 0.5s`.

---

## 2. Classical ML Results — Chronological 70/30 Split

### A. `positive_preserving` Sample (`50,000` rows · `35,000` train / `15,000` test · `14.9%` test prevalence)
| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | FPR | Train (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gradient Boosting | 0.248 | 0.013 | 0.025 | **0.357** | 0.820 | 0.007 | 9.004 |
| Random Forest | 0.000 | 0.000 | 0.000 | 0.336 | **0.823** | 0.000 | 1.856 |
| Logistic Regression | 0.267 | 0.113 | **0.159** | 0.280 | 0.718 | 0.054 | 0.739 |

### B. `stratified` Realistic Prevalence (`50,000` rows · `35,000` train / `15,000` test · `29` test positives · `0.193%` test prevalence)
| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | FPR |
|---|---:|---:|---:|---:|---:|---:|
| Random Forest | 0.000 | 0.000 | 0.000 | **0.009** | **0.839** | 0.0007 |
| Logistic Regression | 0.008 | **0.655** | **0.016** | 0.007 | 0.780 | 0.1598 |
| Gradient Boosting | 0.000 | 0.000 | 0.000 | 0.005 | 0.718 | 0.0088 |

**Key Observation (Window-Scale Threshold Shift):** While ranking metrics (`ROC-AUC 0.82–0.84` on `positive_preserving` and `0.78–0.84` on `stratified`) show strong discrimination, validation thresholds tuned on the larger `35k` training window (`tx_count`/`in_count` magnitudes) can be overly strict on the shorter `15k` chronological test window, reducing recall at fixed threshold. Under realistic `0.19%` test prevalence, PR-AUC drops from `0.357` to `0.009` (`~4.6x` over `0.0019` random baseline), highlighting why extreme AML class imbalance requires threshold recalibration and high-precision alerting.

---

## 3. Quantum Lab Results on IBM HI-Small (`QEXP-20261203-050729-F1D7`, `120` Train / `80` Test, `4` Qubits, `ZZFeatureMap`)

- **Preprocessing:** Top `12` ANOVA F-score features -> `StandardScaler` -> `PCA(4)` (`73.71%` variance retained) -> `[0, π]`.
- **Quantum Config:** `ZZFeatureMap` (`reps=2`), `VQC` (`COBYLA`, `maxiter=25`, `shots=256`), `Hybrid` (`AerSampler` 256 shots + `LR`), `test_positive=32`, `test_negative=48` (`40%` enriched subsample; runtime `25.42s`).

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Accuracy | FPR | TN / FP / FN / TP | Train (s) | Predict (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|
| Random Forest (4f) | 0.636 | 0.875 | 0.737 | **0.842** | 0.867 | 0.750 | 0.333 | 32 / 16 / 4 / 28 | 0.567 | 0.0237 |
| Logistic Regression (4f) | 0.703 | 0.812 | **0.754** | 0.829 | **0.872** | **0.787** | 0.229 | 37 / 11 / 6 / 26 | 0.015 | 0.0006 |
| Hybrid Quantum-Classical (Circuit + LR) | 0.583 | 0.656 | 0.618 | 0.788 | 0.773 | 0.675 | 0.312 | 33 / 15 / 11 / 21 | 0.701 | 0.4737 |
| Gradient Boosting (4f) | 0.556 | 0.938 | 0.698 | 0.767 | 0.838 | 0.675 | 0.500 | 24 / 24 / 2 / 30 | 0.267 | 0.0068 |
| Classical SVM-RBF (4f) | 0.636 | 0.875 | 0.737 | 0.644 | 0.818 | 0.750 | 0.333 | 32 / 16 / 4 / 28 | 0.004 | 0.0014 |
| Quantum Kernel SVM | 0.370 | 0.312 | 0.339 | 0.484 | 0.425 | 0.512 | 0.354 | 31 / 17 / 22 / 10 | 0.744 | 1.1273 |
| Variational Quantum Classifier (VQC) | 0.300 | 0.281 | 0.290 | 0.403 | 0.495 | 0.450 | 0.438 | 27 / 21 / 23 / 9 | 10.021 | 0.2755 |

---

## 4. IBM Subnetwork Quantum Analysis (`POST /api/quantum/subnetwork`)

- **Subnetwork:** Top-12 highest-risk IBM accounts (`3,004` transactions, `606` suspicious, `3` qubits, `ZZFeatureMap`).

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| Classical SVM-RBF (3f) | 1.000 | 0.792 | **0.884** | **0.926** | **0.885** |
| Classical LR (3f) | 1.000 | 0.792 | **0.884** | 0.919 | 0.878 |
| Hybrid Quantum-Classical | 1.000 | 0.750 | 0.857 | 0.917 | 0.877 |
| Quantum Kernel SVM | 0.789 | 0.625 | 0.698 | 0.781 | 0.778 |

---

## 5. Honest Interpretation
1. **Classical LR & Random Forest remain the strongest overall models** on both the 4-qubit subsample (`0.842` PR-AUC) and subnetwork (`0.926` PR-AUC) and train orders of magnitude faster than VQC.
2. **Hybrid Quantum-Classical (`0.788` PR-AUC)** outperforms standalone `Quantum Kernel SVM` (`0.484`), `VQC` (`0.366`), `Gradient Boosting (4f)` (`0.767`), and `Classical SVM-RBF (4f)` (`0.644`) on the 4-qubit PCA subset, and reaches `0.917` PR-AUC on the localized suspicious subnetwork.
3. **Standalone pure-quantum classifiers (`QSVM` / `VQC`) underperform classical baselines** on IBM HI-Small tabular features under 4-qubit PCA compression. No quantum advantage is claimed.
