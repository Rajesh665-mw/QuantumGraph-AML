# QuantumGraph AML — System Architecture

## 1. High-Level Architecture

```mermaid
flowchart LR
    UI["React 18 + Vite UI<br/>(4 Consolidated Modules)"] -->|/api proxy| API["FastAPI Backend<br/>(app/main.py)"]
    API --> CTX["AnalysisContext<br/>(Cached Graph, Features, Patterns, Risk)"]
    CTX --> PROV["TransactionDataProvider<br/>(SyntheticDataProvider / IBMAmlDataProvider)"]
    API --> ML["MLService<br/>(Chronological 70/30 Split, sklearn)"]
    API --> QSVC["QuantumService<br/>(Isolated Subprocess Worker)"]
    QSVC --> QML["Qiskit 2.6.2 + Qiskit Aer 0.18.4<br/>(QSVM, VQC, Hybrid Circuit+LR)"]
    API --> REP["Report Engine<br/>(JSON, Markdown, ReportLab PDF)"]
```

## 2. Frontend Architecture (`frontend/src/`)
- **Primary Navigation (4 Modules):**
  1. `Dashboard` (`pages/Dashboard.jsx`): System KPIs, 5 Recharts visualizations, model performance summary, enriched recent alerts, top-risk accounts, and dynamic `DEMO MODE` disclosure.
  2. `Network Intelligence` (`pages/NetworkIntelligence.jsx`, `components/NetworkPanels.jsx`, `graph/NetworkGraph.jsx`): Bounded interactive React Flow graph, node/edge inspection drawer, 1-hop/2-hop expansion, risk/amount/date filters, integrated Transaction Explorer, Account Directory, 7 Suspicious Pattern views, contextual Reports, and Experimental Quantum Subnetwork drawer.
  3. `Risk Analysis` (`pages/RiskAnalysis.jsx`): Unified account/transaction lookup separating deterministic rule-based risk scores from classical ML predictions and Logistic Regression feature contributions, plus Classical ML training/evaluation curves, Global Explainability, and optional Quantum ML target comparison.
  4. `Quantum Lab` (`pages/QuantumLab.jsx`): Workflow stepper, Qiskit simulation controls (qubits, top-k features, samples, feature map, reps, optimizer, iterations, shots), cancellation, live logs, fair 7-model comparison, PR/ROC curves, confusion matrices, circuit inspection, experiment history, and PDF/Markdown/JSON exports.
- **Secondary Controls:** `components/SettingsDrawer.jsx` (dataset inspection, synthetic regeneration, IBM AML readiness, system status) and `components/ReportExporter.jsx` (contextual PDF/MD/JSON downloads).
- **API Client:** `services/api.js` communicates over `/api` (proxied by Vite in dev to `http://127.0.0.1:8000`).

## 3. Backend Architecture (`backend/app/`)
- **Entry Point (`app/main.py`):** Registers CORS middleware and routers (`dashboard`, `transactions`, `accounts`, `graph`, `patterns`, `analysis`, `ml`, `quantum`, `models`, `explainability`, `reports`, `dataset`), and warms up cached classical ML models in a background thread.
- **Cached Analytical Context (`services/context.py`):** Loads normalized transactions once per dataset fingerprint, computes account aggregates and NetworkX centrality (`app/analysis/features.py`), runs all 7 pattern detectors (`app/analysis/patterns.py`), and initializes the rule-based `RiskEngine` (`app/analysis/risk.py`).

## 4. Replaceable Dataset Provider Architecture (`app/data/providers.py`)
- **`TransactionDataProvider` (ABC):** Enforces standard schema (`app/schemas/transaction.py`: `transaction_id`, `timestamp`, `sender_account`, `receiver_account`, `sender_bank`, `receiver_bank`, `amount`, `currency`, `amount_usd`, `payment_method`, `is_suspicious`).
- **`SyntheticDataProvider`:** Generates reproducible synthetic transactions (`RANDOM_SEED=42`, `10,000` txns, `800` accounts by default) with injected illicit topologies and payroll-like recurring flows.
- **`IBMAmlDataProvider` (Integrated Streaming Provider):** Validates all `5,078,345` rows of `HI-Small_Trans.csv` in `250k`-row chunks (`app/data/ibm_loader.py`), resolves duplicate `Account` columns explicitly, maps descriptive IBM currency names (`US Dollar`, `Euro`, `Yen`, etc.) to ISO codes, joins `Bank Name` from `HI-Small_accounts.csv` (`518,581` rows) using collision-free `{bank_id}-{account}` keys, parses `HI-Small_Patterns.txt` (`370` blocks) for post-hoc reference, and extracts reproducible samples (`positive_preserving`, `stratified`, `temporal_head`, `negative_downsample`) cached in `backend/artifacts/ibm_cache_*.joblib`.
- **Live Switching:** `POST /api/dataset/switch` swaps `SyntheticDataProvider` and `IBMAmlDataProvider` at runtime and resets cached ML/quantum state so metrics never mix.

## 5. Graph Analysis & Pattern Detection
- **Bounded Subgraph Builder (`app/graph/builder.py`):** Never sends the full network to the browser. Uses `overview`, `neighborhood` (1-hop / 2-hop), and `pattern_graph` with risk/amount/date filtering, prioritizing suspicious and high-value edges (`<= 600` edges) and computing deterministic `nx.spring_layout` coordinates.
- **7 Modular Detectors (`app/analysis/patterns.py`):** `fan_in`, `fan_out`, `layering`, `circular`, `rapid_movement`, `burst`, and `structuring`. Recurring relationships (consistent with payroll/billing) are discounted via `recurring_fraction`.

## 6. Risk Scoring & Explainability
- **Rule-Based Risk (`app/analysis/risk.py`):** Noisy-OR aggregation across 12 named components (`score = 100 * (1 - prod(1 - strength_i * value_i))`), mapped to `LOW` (0–24), `MEDIUM` (25–49), `HIGH` (50–74), and `CRITICAL` (75–100).
- **Evidence-Based Explainability (`app/explainability/explain.py`):** Produces deterministic human-readable reasons from actual feature thresholds, detected patterns, and Logistic Regression `coefficient * standardized_value` contributions.

## 7. Classical & Quantum ML Pipelines
- **Classical ML (`app/services/ml_service.py`):** Chronological 70/30 split with windowed feature construction (`app/models/features.py`) so no future data or labels leak across the split. Trains Logistic Regression, Random Forest, and HistGradientBoosting with validation-slice threshold tuning for F1/PR-AUC.
- **Quantum Simulation Subprocess (`app/services/quantum_service.py`, `app/quantum/worker.py`, `app/quantum/qml.py`):** Executes quantum experiments in an isolated subprocess to keep FastAPI responsive and avoid OpenMP/threading conflicts. Supports cancellation, timeouts (`600s`), history persistence (`quantum_history.json`), subnetwork analysis, and target comparison.

## 8. Investigation & Experiment Reporting (`app/services/reports.py`)
- Persists investigation JSON records (`backend/artifacts/reports/INV-*.json`) and exports self-contained **PDF** (ReportLab), **Markdown**, and **JSON** packages for accounts, transactions, and Quantum Lab experiments.
