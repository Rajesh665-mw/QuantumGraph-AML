# Quantum Methodology — QuantumGraph AML

## 1. Research Hypothesis & Role of Quantum Computing
Anti-money laundering (AML) networks exhibit extreme class imbalance and non-linear structural interactions across transaction velocity, counterparty dispersion, pass-through ratios, and graph centrality. Rather than attempting to process millions of payment edges inside a quantum computer, **QuantumGraph AML** uses classical graph analytics for scalable filtering and investigates whether small-scale **quantum feature maps, quantum kernels, and hybrid quantum-classical circuits** offer useful inductive biases on compact, graph-derived feature representations.

We investigate five research questions:
1. **Quantum Feature Mapping:** How different rotation and entangling circuits (`Z`, `ZZ`, and `RY` angle encoding) embed normalized AML features into Hilbert space.
2. **Quantum Kernel Learning:** Whether `FidelityStatevectorKernel` inner products between encoded AML transactions separate suspicious patterns cleanly under a classical SVM.
3. **Variational Quantum Classifiers (VQC):** How parameterized `RealAmplitudes` ansatzes trained with `COBYLA` or `SPSA` behave on imbalanced AML subsets under finite shot noise.
4. **Hybrid Quantum-Classical Feature Extraction:** Whether concatenating shot-sampled quantum observables ($\langle Z_i \rangle$, $\langle Z_i Z_{i+1} \rangle$, Hamming density) with classical PCA features improves linear separability.
5. **Subnetwork & Target Inspection:** Applying local quantum simulation strictly to bounded suspicious subnetworks or individual flagged targets identified by the classical graph engine.

---

## 2. Leakage-Free Preprocessing Pipeline
Every preprocessing transform is fitted **exclusively on the training subset** (`Ra`), then applied unchanged to the held-out test subset (`Rb`):

```text
Chronological Split (70% Train / 30% Test)
  └── Stratified / Positive-Enriched Subsampling (bounded for CPU simulation)
        └── ANOVA F-Test Feature Selection (Top k features, k = 4..24)
              └── StandardScaler (zero mean, unit variance)
                    └── PCA Projection (n_components = n_qubits, 2..6)
                          └── MinMaxScaler ([0, π] rotation angles)
```

- **No Silent Truncation:** Selected feature names, F-scores, and cumulative PCA explained variance ratio are explicitly recorded and displayed in the UI and exported reports.

---

## 3. Quantum Feature Encodings
Given a reduced feature vector $x \in [0, \pi]^n$ for $n \in [2, 6]$ qubits:
1. **ZZ Feature Map (`zz`):** Uses `qiskit.circuit.library.zz_feature_map(feature_dimension=n, reps=r)` with Hadamard layers, single-qubit phase rotations, and pairwise $ZZ$ entangling interactions across qubits.
2. **Z Feature Map (`z`):** Uses `z_feature_map(feature_dimension=n, reps=r)` — product-state phase encoding without two-qubit entanglement, serving as a controlled ablation against `ZZFeatureMap`.
3. **Angle Encoding (`angle`):** Custom `QuantumCircuit(n)` applying parameterized $R_Y(x_i)$ rotations across $n$ qubits repeated `fm_reps` times.

---

## 4. Implemented Quantum & Hybrid Models
1. **Quantum Kernel SVM (`quantum_kernel_svm`):**
   - Computes pairwise state fidelities $K_{ij} = |\langle \phi(x_i) | \phi(x_j) \rangle|^2$ using Qiskit's `FidelityStatevectorKernel` (exact CPU statevector simulation).
   - Trains `SVC(kernel="precomputed", class_weight="balanced")` on the training kernel matrix $K_{\text{train}}$ and evaluates on $K_{\text{test, train}}$.
2. **Variational Quantum Classifier (`quantum_vqc`):**
   - Combines the selected feature map with a `RealAmplitudes(num_qubits=n, reps=ansatz_reps)` variational ansatz, transpiled to Aer basis gates (`rx, ry, rz, cx, h, p, u, sx, x`).
   - Optimizes variational parameters using `COBYLA` or `SPSA` with `qiskit_aer.primitives.SamplerV2` (`shots` configurable from `64` to `2048`).
3. **Hybrid Quantum-Classical Model (`hybrid`):**
   - Encodes each sample via the selected feature map, adds a CNOT entangling layer and measurement across all qubits, and executes batch shot sampling on `AerSampler(default_shots=shots)`.
   - Extracts $2n$ quantum circuit expectation features per transaction: $n$ single-qubit expectations $\langle Z_i \rangle$, $(n - 1)$ adjacent correlations $\langle Z_i Z_{i+1} \rangle$, and mean normalized Hamming weight.
   - Concatenates `[PCA_features, Quantum_observables]` and trains a standardized `LogisticRegression(class_weight="balanced")` classifier.

---

## 5. Fair Classical Baseline Protocol
All 7 models are evaluated on the **exact same subsample, selected features, PCA projection, train/test split, and metric suite**:
- **Classical Baselines:** `Logistic Regression`, `Random Forest`, `Gradient Boosting`, and `Classical SVM-RBF`.
- **Imbalance-Aware Metrics:** Precision, Recall, F1-score, **PR-AUC** (primary selection criterion), ROC-AUC, Accuracy, False Positive Rate, Confusion Matrix, `train_seconds`, and `predict_seconds`.

---

## 6. Scientific Transparency & Simulator Scope
- **Local CPU Simulation:** All executions run via `Qiskit 2.6.2`, `Qiskit Aer 0.18.4`, and `Qiskit Machine Learning 0.9.1` in an isolated CPU worker process. No IBM Quantum QPU hardware is used.
- **No Quantum Advantage Claimed:** Where classical baselines outperform quantum models on tabular AML subsets, the UI and reports display those results directly.
