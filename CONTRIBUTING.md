# Contributing to QuantumGraph AML

Thank you for your interest in contributing to **QuantumGraph AML**.

## Development Setup

1. **Fork and clone** the repository:
   ```powershell
   git clone https://github.com/Rajesh665-mw/QuantumGraph-AML.git
   cd QuantumGraph-AML
   ```
2. **Backend (Python 3.11 recommended for Qiskit + Qiskit Aer):**
   ```powershell
   cd backend
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. **Frontend (Node.js 18+):**
   ```powershell
   cd frontend
   npm install
   ```

## Verification Before Submitting a PR

- Run the backend test suite:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m pytest -v
  ```
- Verify the frontend production build:
  ```powershell
  cd frontend
  npm run build
  ```

## Guidelines

- **Keep large datasets and artifacts out of Git:** Never commit `.csv`/`.txt` raw IBM AML files, `.env` files, credentials, `.joblib` caches, `.venv/`, or `node_modules/`.
- **Scientific honesty:** Preserve leakage-free chronological splits, clearly distinguish simulated/synthetic benchmarks from real financial data, and report classical vs. quantum comparisons accurately without claiming unverified quantum advantage.
- **Keep changes focused:** Submit small, well-tested pull requests with clear commit messages against the `main` branch.
