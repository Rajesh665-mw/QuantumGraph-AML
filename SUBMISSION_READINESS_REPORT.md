# QuantumGraph AML — Submission Readiness Report

**Hackathon:** qBraid Quantum Hackathon · **Challenge:** Challenge 3 (Northern Trust — Detecting Illicit Money Movement in High-Value Payments)
**Status Date:** 2026-12-03
**Live App URL:** `http://localhost:5173` (Backend API Docs: `http://127.0.0.1:8000/docs`)

---

## 1. Feature Verification Matrix

| Area / Feature | Status | Evidence & Notes |
|---|---|---|
| 4-Module Navigation (`Dashboard`, `Network Intelligence`, `Risk Analysis`, `Quantum Lab`) + Settings Drawer | **VERIFIED** | Implemented in `AppLayout.jsx`, `App.jsx`, `SettingsDrawer.jsx`; legacy routes redirect cleanly; Vite build succeeded. |
| Dashboard KPIs, 5 Charts, Enriched Alerts, Top Risk Accounts, Dataset Banner | **FIXED AND VERIFIED** | Added `total_volume_usd`, `suspicious_accounts`, `high_risk_transactions` to `/api/dashboard/overview`; verified live `200 OK` and `test_dashboard`. |
| Network Intelligence Graph, 1-hop/2-hop Expansion, Risk/Amount/Date Filters | **VERIFIED** | Verified `/api/graph`, `/api/graph/account/{id}`, `NetworkGraph.jsx`, and filter queries (`risk_level`, `min_amount`, `include_normal`). |
| 7 Suspicious Pattern Detectors (`fan_in`, `fan_out`, `layering`, `circular`, `rapid_movement`, `burst`, `structuring`) | **FIXED AND VERIFIED** | Fixed empty-DataFrame and tz-aware timestamp edge cases in `patterns.py` & `features.py`; verified via `test_analysis.py`. |
| Transaction Explorer, Account Directory & Contextual Reports (PDF/MD/JSON) | **VERIFIED** | Verified `/api/transactions`, `/api/accounts`, `/api/reports/generate`, and `/api/reports/{id}/download` (`pdf`, `md`, `json`). |
| Risk Analysis (Rule-Based 0–100 Score vs Classical ML + Explainability) | **VERIFIED** | Verified `/api/analysis/summary`, `/api/explainability/*`, `/api/ml/train`, `/api/ml/results` (LR, RF, Gradient Boosting). |
| Python 3.11 Virtual Environment & Qiskit Stack (`backend\.venv`) | **FIXED AND VERIFIED** | Installed Python `3.11.1`, `qiskit==2.6.2`, `qiskit-aer==0.18.4`, `qiskit-machine-learning==0.9.1` isolated from global Python `3.14.6`. |
| Quantum Lab (3 Feature Maps, QSVM, VQC, Circuit Hybrid Model, 4 Classical Baselines, Shots, Cancel, History, PDF/MD/JSON Export) | **FIXED AND VERIFIED** | Executed live 7-model experiment `QEXP-20261202-022746-C991`, verified `shots` config, cancellation, history, and PDF/MD/JSON exports. |
| Subnetwork Quantum Analysis (`POST /api/quantum/subnetwork`) & Target Comparison (`POST /api/quantum/compare-target`) | **VERIFIED** | Verified live API execution on 375-txn subnetwork and target `TX009638`, plus UI drawers/panels in Network Intelligence & Risk Analysis. |
| Interactive Headless/DevTools Browser UI Click-Through | **NOT VERIFIED** | Chrome remote debugging (`DevToolsActivePort`) was unavailable on the host; visual DOM interaction was not executed via browser automation. |
| IBM AML HI-Small Dataset Integration (`IBMAmlDataProvider`) | **FIXED AND VERIFIED** | Stream-validated all `5,078,345` rows of `HI-Small_Trans.csv` (`106.32s`, `546.9 MB` peak RSS), resolved duplicate `Account` headers & cross-bank collisions, verified `positive_preserving` & `stratified` sampling, 7 detectors, ML, QML, and live UI switcher. See [IBM_AML_INTEGRATION_REPORT.md](IBM_AML_INTEGRATION_REPORT.md). |

---

## 2. Tests Executed & Results

### Backend Test Suite (`backend\.venv\Scripts\python.exe -m pytest -v`)
- **Result:** **31 passed, 0 failed** in `48.55s` (`4` FastAPI/COBYLA warnings).
- **Suites:**
  - `tests/test_analysis.py` (7 passed): All pattern detectors, injected pattern recovery, payroll discounting, risk score bounds/separation, account feature consistency, burst & empty-DataFrame / tz-aware timestamp edge cases.
  - `tests/test_api.py` (10 passed): Health, dataset info, dashboard KPIs & charts, transaction filtering/sorting/pagination, 404/422 error handling, account intelligence, bounded graph + filters, patterns/analysis, explainability, ML train & comparison, PDF/MD/JSON reports.
  - `tests/test_data.py` (7 passed): Reproducibility, schema/labels, provider stats, missing columns rejection, IBM adapter schema mapping & missing-file handling, mode switching.
  - `tests/test_ml_quantum.py` (7 passed): Chronological leakage-free split, confusion/FPR/single-class metrics, graceful Qiskit-unavailable fallback, config clamping & warnings (`shots`, `n_qubits`, `top_k_features`), all 3 feature maps, full 7-model execution, API job lifecycle + history + PDF/MD/JSON exports + subnetwork + target comparison + cancel.

### Frontend Production Build (`cd frontend && npm run build`)
- **Result:** **Succeeded** (`vite build` transformed `2219` modules in `18.21s`, outputting `dist/index.html`, `dist/assets/index-4uXSX4Uc.css`, `dist/assets/index-BOAkepla.js`).

### Live End-to-End API Verification (`http://127.0.0.1:5173` -> `http://127.0.0.1:8000`)
- **Result:** **Passed** across `/`, `/network`, `/risk`, `/quantum`, `/docs`, `/api/dataset/info`, `/api/dashboard/overview`, `/api/dashboard/transactions`, `/api/graph`, `/api/graph/account/{id}`, `/api/transactions`, `/api/patterns/summary`, `/api/analysis/summary`, `/api/explainability/{tx_id}`, `/api/ml/results`, `/api/models/comparison`, `/api/quantum/results`, `/api/quantum/history`, `/api/quantum/export` (`pdf`/`md`/`json`), `/api/quantum/subnetwork`, `/api/quantum/compare-target`, `/api/quantum/cancel`, `/api/reports/generate`, `/api/reports/{id}/download`, and negative `404`/`422` checks.

---

## 3. Security & Repository Hygiene Checks
- **Secrets Scan:** `Select-String` across `backend/app`, `frontend/src`, and `.env.example` found **0** API keys, private keys, tokens, or credentials.
- **Gitignore Created:** Added `.gitignore` excluding `.env`, `backend/.venv/`, `frontend/node_modules/`, `frontend/dist/`, `backend/artifacts/`, `__pycache__/`, `.pytest_cache/`, `*.joblib`, and `*.log`.
- **`.env` Presence:** Confirmed `.env` does not exist; only safe `.env.example` is present.
- **Git Status:** Repository is not yet initialized as a Git repo (`git status` reports no `.git` directory).

---

## 4. Documentation Created / Updated
- `README.md` — Complete judge-ready project overview, architecture, setup, APIs, experimental results, and roadmap.
- `docs/ARCHITECTURE.md` — System, frontend, backend, data provider, graph, risk, ML, quantum, and reporting architecture with Mermaid diagram.
- `docs/QUANTUM_METHODOLOGY.md` — Quantum feature maps, QSVM, VQC, Hybrid circuit-measurement pipeline, leakage controls, and simulator scope.
- `docs/EXPERIMENTAL_RESULTS.md` — Recorded synthetic-data classical & quantum benchmark results (`QEXP-20261202-022746-C991`, full split, subnetwork, target comparison).
- `docs/ROADMAP.md` — 8-stage prototype-to-production roadmap.
- `docs/LIMITATIONS.md` — Honest disclosure of synthetic/IBM data regimes, CPU simulation bounds, and classical superiority on current subsets.
- `docs/SCIENTIFIC_VALIDATION_AUDIT.md` — Post-IBM independent data count, leakage, split prevalence, pattern alignment, and performance audit.
- `HACKATHON_PRESENTATION_CONTENT.md` — 7-slide Northern Trust judge presentation deck content.
- `SUBMISSION_READINESS_REPORT.md` — This submission verification report.

---

## 5. Known Limitations
- Synthetic placeholder dataset only (IBM AML `HI-Small` integration is deferred to the separate dataset task).
- Local CPU quantum simulation only (`2–6` qubits, `<= 240` train / `<= 200` test samples); no real QPU execution.
- Classical models (`Classical SVM-RBF` `1.000` PR-AUC on subsample, `Gradient Boosting` `0.989` PR-AUC on full split) outperform standalone `Quantum Kernel SVM` (`0.632`) and `VQC` (`0.604`); no quantum advantage is claimed.

---

## 6. Remaining Actions for the User
1. **Manual UI Walkthrough & Screenshots:** Open `http://localhost:5173` in your browser to visually inspect all 4 modules and capture screenshots for Slide 5 of `HACKATHON_PRESENTATION_CONTENT.md`.
2. **Team Info:** Fill in team member names and roles in `README.md` and `HACKATHON_PRESENTATION_CONTENT.md`.
3. **Private GitHub Push:** Review `git status` after `git init` and run the GitHub submission commands provided in the final response.
