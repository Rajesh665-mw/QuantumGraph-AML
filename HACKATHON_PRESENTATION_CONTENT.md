# QuantumGraph AML — Hackathon Presentation Content (7 Slides)

**Event:** qBraid Quantum Hackathon · **Challenge:** Challenge 3 — Northern Trust: Detecting Illicit Money Movement in High-Value Payments

---

## Slide 1: QuantumGraph AML — Overview & Team
**Subtitle:** Hybrid Quantum-Classical Intelligence for High-Value Payment Networks

- **Challenge:** qBraid Quantum Hackathon — Challenge 3 (Partner: **Northern Trust**)
- **Core Idea:** Combine scalable classical graph analytics and explainable AML scoring with experimental Qiskit quantum machine learning on bounded, high-value suspicious subnetworks.
- **Design Principle:** Classical intelligence handles scale, filtering, and explainability; quantum circuits are evaluated honestly as a research layer without fabricated quantum advantage.
- **Team:** *[Insert Team Member Names & Roles here before presentation]*

---

## Slide 2: Problem Statement — Illicit Money Movement in High-Value Payments
- **Extreme Class Imbalance:** Illicit transfers represent a tiny fraction of high-value institutional payment flows, causing naive accuracy metrics to mislead.
- **Multi-Hop Evasion Topologies:** Laundering schemes hide behind structural patterns — **fan-in**, **fan-out**, **layering chains**, **circular flows**, **rapid pass-through**, **bursts**, and **threshold structuring**.
- **Analyst Bottleneck:** Financial crime investigators need traceable, evidence-backed explanations rather than opaque black-box scores.

---

## Slide 3: Proposed Solution & System Architecture
- **4 Consolidated Investigation Modules:**
  1. **Dashboard:** Network-wide KPIs, temporal/amount/risk/pattern charts, model summary, and enriched alert feed.
  2. **Network Intelligence:** Bounded React Flow graph (1-hop/2-hop expansion, risk/amount/date filters), 7 pattern detectors, transaction/account explorers, PDF/MD/JSON reports, and **Quantum Subnetwork Analysis**.
  3. **Risk Analysis:** Clear separation between **Rule-Based Risk Score** (12-component noisy-OR, `0–100`) and **Classical ML Predictions** (LR, RF, Gradient Boosting) + feature-level explainability and optional **Quantum Comparison**.
  4. **Quantum Lab:** End-to-end Qiskit Aer & Statevector research workbench.
- **Replaceable Data Layer:** `TransactionDataProvider` supports the current synthetic generator and includes an unverified `IBMAmlDataProvider` adapter ready for future `HI-Small_Trans.csv` integration.

---

## Slide 4: Hybrid Quantum-Classical Methodology
- **Why Hybrid (Not Full-Graph Quantum):** Today's NISQ/CPU simulators cannot ingest millions of edges; classical graph analytics isolate compact candidate features first.
- **Leakage-Free Quantum Pipeline:**
  `Chronological Split` → `ANOVA Top-k Features` → `StandardScaler` → `PCA (2–6 Qubits)` → `[0, π] Scaling` → `Quantum Feature Map (ZZ / Z / RY Angle)`
- **Three Quantum Approaches Tested (Qiskit 2.6.2 + Aer 0.18.4):**
  1. **Quantum Kernel SVM:** `FidelityStatevectorKernel` + `SVC(kernel="precomputed")`.
  2. **Variational Quantum Classifier (VQC):** `RealAmplitudes` ansatz + `COBYLA`/`SPSA` on `AerSampler`.
  3. **Hybrid Quantum-Classical Model:** Shot-based quantum circuit measurements ($\langle Z_i \rangle, \langle Z_i Z_{i+1} \rangle$, Hamming density) concatenated with PCA features for classical classification.

---

## Slide 5: Application Prototype Walkthrough
*(Capture live screenshots from `http://localhost:5173` on presentation day)*
- **Dashboard (`/`):** Live KPI strip, `DEMO MODE` disclosure, 5 charts, enriched alerts jumping straight to graph/risk views.
- **Network Intelligence (`/network`):** Interactive suspicious subgraph, node/edge inspection drawer, pattern highlighting, and `Quantum Subnetwork` drawer.
- **Risk Analysis (`/risk`):** Side-by-side Rule-Based Score vs Classical ML probabilities, LR feature contribution bars, PR/ROC curves, and `Run Quantum comparison`.
- **Quantum Lab (`/quantum`):** Live circuit diagram (`ZZFeatureMap` depth/gates), 7-model metrics table, confusion matrices, experiment history, and PDF/MD/JSON exports.

---

## Slide 6: Preliminary Experimental Results (Synthetic Data)
*All results from local CPU simulation on synthetic data (`QEXP-20261202-022746-C991`, 120 train / 80 test, 4 qubits, `ZZFeatureMap`):*

- **Full Chronological Classical Split (`3,000` test txns, `9.3%` prevalence):**
  - Gradient Boosting PR-AUC: **0.989** · Random Forest PR-AUC: **0.927** (F1 **0.877**) · Logistic Regression PR-AUC: **0.848**
- **Fair 7-Model Same-Subsample Comparison:**
  - Classical SVM-RBF: **1.000** PR-AUC (`0.004s`) · Random Forest: **0.988** · **Hybrid Quantum-Classical: 0.972** (`0.770s`) · Gradient Boosting: **0.959** · Logistic Regression: **0.945**
  - Standalone Quantum Kernel SVM: **0.632** PR-AUC · VQC: **0.604** PR-AUC (`27.4s`)
- **Subnetwork Analysis (`375` txns, 3 qubits):** Classical SVM-RBF **0.926** vs Quantum Kernel SVM **0.914** vs Classical LR **0.910**.
- **Key Finding:** Classical models outperform standalone QSVM/VQC; hybrid quantum-circuit embeddings strongly improve over standalone quantum models (`0.972` vs `0.632`), motivating deeper study on real AML data.

---

## Slide 7: Research Roadmap
1. **Done:** Streamlined 4-module prototype, 7 pattern detectors, classical ML, Qiskit 2.6.2 / Aer 0.18.4 backend, 31 passing tests.
2. **Next (Separate Task):** Integrate & verify **IBM AML HI-Small** dataset (`IBMAmlDataProvider`) with natural `<0.2%` class imbalance.
3. **Research:** Trainable quantum kernel alignment, Nyström kernel scaling, QUBO/QAOA for dense suspicious subgraph discovery.
4. **Hardware & Scale:** Benchmark GPU-accelerated Aer simulation and real QPU execution via qBraid / IBM Quantum on compact subproblem benchmarks.
