# IBM AML HI-Small — Sampling Methodology

## 1. Motivation (16 GB RAM CPU Constraints)
`HI-Small_Trans.csv` contains `5,078,345` transactions across `518,581` accounts (`475.6 MB` on disk). Constructing full-graph centrality, pattern DFS, and ML/QML matrices across all `5.07M` rows simultaneously exceeds interactive memory/latency budgets on a 16 GB RAM laptop. Therefore, `backend/app/data/ibm_loader.py` performs **single-pass streaming validation** over all `5,078,345` rows followed by reproducible, documented sampling.

---

## 2. Supported Sampling Strategies (`seed=42` default)

1. **`positive_preserving` (Default for Interactive Investigation & Quantum Subsamples)**
   - **Mechanism:** Retains all `5,177` positive laundering transactions (`Is Laundering == 1`) plus a single-pass uniform reservoir sample of negatives up to `sample_size` (`50,000` default -> `5,177` positives + `44,823` negatives = `10.354%` sample prevalence).
   - **Use case:** Ensures enough illicit examples exist inside a `50k` working slice for pattern detection, graph inspection, and ML/QML comparisons.
   - **Caveat:** Sample prevalence (`10.35%`) is artificially higher than operational prevalence (`0.102%`); do **not** report precision/FPR on this sample as production alert rates.

2. **`stratified` (Realistic Operational Class Prevalence)**
   - **Mechanism:** Preserves the exact `0.1019%` original positive prevalence across `sample_size` rows (e.g., `50,000` rows -> `51` positives + `49,949` negatives = `0.102%` prevalence).
   - **Use case:** Honest evaluation of false-positive rates and PR-AUC under realistic extreme class imbalance (`980 : 1`).

3. **`temporal_head` (Contiguous Time-Window Sampling)**
   - **Mechanism:** Retains the earliest `sample_size` transactions in chronological order, preserving local subgraph connectivity and natural time-window prevalence.
   - **Use case:** Time-coherent graph motif and burst/layering studies.

4. **`negative_downsample` (Ratio-Controlled Downsampling)**
   - **Mechanism:** Retains all positives plus `neg_pos_ratio * positives` uniformly sampled negatives (e.g. `20:1`).
   - **Use case:** Controlled imbalance-sweep ablation studies.

---

## 3. Reproducibility & Audit Trail
Every loaded IBM sample stores a `sampling_report` object containing:
- `strategy`, `seed`, `requested_sample_size`, `chunk_size`
- `original_positive_count`, `original_negative_count`, `original_prevalence`
- `sample_total_rows`, `sample_positive_count`, `sample_negative_count`, `sample_prevalence`
- Cached compressed artifact key (`ibm_cache_<sha256>.joblib`) keyed by file path, size, mtime, strategy, sample size, ratio, and seed.
