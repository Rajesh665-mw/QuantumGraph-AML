# QuantumGraph AML — Development & Research Roadmap

## Stage 1: Synthetic-Data Hybrid Prototype *(Completed)*
- Replaceable `TransactionDataProvider` abstraction and reproducible synthetic AML generator (`10,000` txns, `800` accounts).
- 7 modular suspicious pattern detectors (`fan_in`, `fan_out`, `layering`, `circular`, `rapid_movement`, `burst`, `structuring`) with recurring-payroll discounting.
- Deterministic 12-component noisy-OR rule-based risk engine and evidence-based explainability.
- Leakage-free chronological classical ML pipeline (Logistic Regression, Random Forest, Gradient Boosting).
- Real Qiskit 2.6.2 + Qiskit Aer 0.18.4 CPU quantum backend (QSVM, VQC, Hybrid circuit-measurement model, 3 feature maps, 7-model fair comparison, subnetwork analysis, target comparison).
- Streamlined 4-module React UI (`Dashboard`, `Network Intelligence`, `Risk Analysis`, `Quantum Lab`) with Settings drawer and PDF/Markdown/JSON report exports.

## Stage 2: IBM AML Dataset Integration *(Completed — HI-Small Streaming & Provider)*
- Audited `HI-Small_Trans.csv` (`5,078,345` rows), `HI-Small_accounts.csv` (`518,581` rows), and `HI-Small_Patterns.txt` (`370` blocks).
- Resolved duplicate `Account` CSV header columns, cross-bank account collisions (`{bank_id}-{account}`), and full-name currency strings (`US Dollar` -> `USD`, etc.).
- Implemented streaming `250k`-chunk validation, 4 sampling strategies (`positive_preserving`, `stratified`, `temporal_head`, `negative_downsample`), compressed artifact caching, and live UI provider switching (`POST /api/dataset/switch`).

## Stage 3: Realistic Imbalanced AML Evaluation *(In Progress — Initial Stratified Baseline Complete)*
- Evaluated `stratified` `0.102%`-prevalence IBM HI-Small samples (`980:1` imbalance) alongside `positive_preserving` (`10.35%`) samples.
- Next: Add window-duration-normalized account rates and precision@k alert-budget calibration to eliminate chronological threshold shift.

## Stage 4: Improved Graph-Derived Features *(Planned)*
- Add temporal motif counts, strongly connected component features, k-core numbers, and dynamic community embeddings inside sliding time windows.
- Evaluate inductive graph neural network (GraphSAGE/GAT) baselines alongside tabular ensembles.

## Stage 5: Quantum Classifier & Hybrid Model Experiments *(In Progress — v1 Complete, Deepening)*
- Benchmark expressibility and kernel alignment across `ZZFeatureMap`, `ZFeatureMap`, `RY` angle encoding, and data-reuploading circuits.
- Experiment with trainable quantum kernel alignment and Nyström low-rank kernel approximations to scale beyond 240 training samples.

## Stage 6: Quantum Optimization & Graph Subproblem Exploration *(Planned)*
- Formulate dense suspicious-community / k-densest subgraph detection and alert triage selection as QUBO problems solvable via QAOA on small candidate subgraphs.

## Stage 7: Larger-Scale Performance & Hardware Evaluation *(Planned)*
- Benchmark GPU-accelerated `qiskit-aer-gpu` simulation and validate noise-resilient transpiled circuits on real QPU hardware (e.g., via qBraid / IBM Quantum) on small benchmark slices.

## Stage 8: Production-Oriented Architecture & Governance *(Planned)*
- Add role-based authentication, persistent PostgreSQL/graph database backing, streaming transaction ingestion, model registry versioning, and audit logging.
