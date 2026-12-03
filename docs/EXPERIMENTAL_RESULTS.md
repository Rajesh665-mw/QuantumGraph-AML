# Experimental Results — QuantumGraph AML

> **SYNTHETIC DATA DISCLAIMER:** All results below were recorded on the **Synthetic Demo Dataset** (`10,000` transactions, `800` accounts, `905` labelled suspicious transactions, `RANDOM_SEED=42`). Synthetic labels are produced by the same generator archetypes that plant illicit patterns, so these benchmarks validate pipeline integrity and relative behavior rather than real-world financial crime detection accuracy.
>
> **LOCAL SIMULATION DISCLAIMER:** All quantum experiments ran on **local CPU simulators** (`Qiskit 2.6.2`, `Qiskit Aer 0.18.4`, `Qiskit Machine Learning 0.9.1`). No physical QPU hardware was used, and no quantum advantage is claimed.

---

## 1. Classical ML — Full Chronological Split

- **Split Protocol:** Chronological (`70%` train: `7,000` transactions, `626` positives; `30%` test: `3,000` transactions from `2026-01-30 16:01:00`, `279` positives, `9.3%` test prevalence).
- **Leakage Controls:** Windowed graph and account features are computed separately inside train and test windows; decision thresholds are tuned on the final `20%` of the training window.

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | FPR | Train Time (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gradient Boosting | 0.726 | 0.996 | 0.840 | **0.989** | 0.999 | 0.039 | 6.972 |
| Random Forest | 0.783 | 0.996 | **0.877** | 0.927 | 0.993 | 0.028 | 1.300 |
| Logistic Regression | 0.771 | 0.857 | 0.812 | 0.848 | 0.891 | 0.026 | 0.172 |

---

## 2. Fair Classical vs Quantum Subsample Experiment (`QEXP-20261202-022746-C991`)

- **Configuration:** `4` qubits, top `12` ANOVA F-score features -> `StandardScaler` -> `PCA` (`4` components, `76.16%` variance retained) -> `MinMaxScaler([0, π])` (all fitted strictly on training subset).
- **Feature Map:** `ZZFeatureMap` (`reps=2`, circuit depth `32`, `4` parameters).
- **Subset Size:** `120` training samples / `80` test samples (positive-enriched for CPU tractability).
- **VQC Optimizer:** `COBYLA` (`maxiter=25`, `AerSampler`).
- **Total Experiment Runtime:** `43.13s`.

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Accuracy | FPR | Train (s) | Predict (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Classical SVM-RBF (4f) | 0.941 | 1.000 | 0.970 | **1.000** | 1.000 | 0.975 | 0.042 | 0.004 | 0.0014 |
| Random Forest (4f) | 0.966 | 0.875 | 0.918 | 0.988 | 0.992 | 0.938 | 0.021 | 0.599 | 0.0235 |
| Hybrid Quantum-Classical (Circuit + LR) | 0.912 | 0.969 | 0.939 | 0.972 | 0.982 | 0.950 | 0.062 | 0.770 | 0.4830 |
| Gradient Boosting (4f) | 0.964 | 0.844 | 0.900 | 0.959 | 0.979 | 0.925 | 0.021 | 0.199 | 0.0082 |
| Logistic Regression (4f) | 0.914 | 1.000 | 0.955 | 0.945 | 0.970 | 0.963 | 0.062 | 0.016 | 0.0006 |
| Quantum Kernel SVM | 0.565 | 0.406 | 0.473 | 0.632 | 0.699 | 0.637 | 0.208 | 0.842 | 1.2791 |
| Variational Quantum Classifier (VQC) | 0.571 | 0.500 | 0.533 | 0.604 | 0.629 | 0.650 | 0.250 | 27.436 | 0.7253 |

---

## 3. Subnetwork Quantum Analysis (`POST /api/quantum/subnetwork`)

- **Scope:** Top-risk 12-account subnetwork (`375` transactions, `3` qubits, `ZZFeatureMap`, `65/35` train/test split).

| Model | PR-AUC | F1 |
|---|---:|---:|
| Classical SVM-RBF (3f) | **0.926** | 0.754 |
| Quantum Kernel SVM | 0.914 | 0.500 |
| Classical LR (3f) | 0.910 | 0.449 |
| Hybrid Quantum-Classical | 0.889 | 0.417 |

---

## 4. Target-Level Quantum Comparison (`POST /api/quantum/compare-target`)

- **Target:** `TX009638` (fitted on `80`-sample PCA-reduced training slice, `4` qubits, `ZZFeatureMap`):
  - `Classical LR (reduced)`: `0.9762`
  - `Classical SVM-RBF (reduced)`: `0.7269`
  - `Quantum Kernel SVM`: `0.5124` (Δ vs LR: `-0.4638`)
  - `Hybrid Quantum-Classical`: `0.9215` (Δ vs LR: `-0.0548`)

---

## 5. Honest Interpretation
1. **Classical baselines remain strongest:** `Classical SVM-RBF` (`1.000` PR-AUC on subsample) and `Gradient Boosting` (`0.989` PR-AUC on full chronological split) outperform standalone quantum classifiers on these tabular features and execute 100–1000x faster than VQC simulation.
2. **Hybrid circuit-measurement learning recovers strong performance:** Augmenting classical PCA features with shot-sampled quantum observables ($\langle Z_i \rangle, \langle Z_i Z_{i+1} \rangle$) raised PR-AUC from `0.632` (QSVM) / `0.604` (VQC) to `0.972` (`Hybrid`).
3. **Subnetwork localization shows promise:** On the localized `375`-transaction subnetwork, `Quantum Kernel SVM` (`0.914` PR-AUC) performed closely to `Classical LR` (`0.910`), warranting further study on real-world AML graphs such as IBM AML `HI-Small`.
