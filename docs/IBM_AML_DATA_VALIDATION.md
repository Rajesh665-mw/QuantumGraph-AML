# IBM AML HI-Small — Data Validation & Quality Report

> **Source Files Audited (Read-Only):**
> - `datasets/ibm_aml/HI-Small_Trans.csv` (`475,664,283` bytes)
> - `datasets/ibm_aml/HI-Small_accounts.csv` (`34,053,187` bytes)
> - `datasets/ibm_aml/HI-Small_Patterns.txt` (`323,844` bytes)

---

## 1. Streaming Validation Summary (`chunk_size = 250,000`)

| Metric | Observed Value | Notes |
|---|---:|---|
| Total rows examined (`HI-Small_Trans.csv`) | `5,078,345` | Streamed in `250k`-row chunks (`106.32s` total, peak RSS `546.9 MB`) |
| Valid rows | `5,078,345` | `100.0%` parsed cleanly (`Timestamp`, `Amount Paid > 0`, IDs, `Is Laundering in {0, 1}`) |
| Invalid rows | `0` | `0` invalid timestamps, `0` non-positive amounts, `0` missing values |
| Exact duplicate rows (hash check) | `9` | Detected via 64-bit row hash (`pd.util.hash_pandas_object`) |
| Duplicate header column names | `['Account']` | `Account` appears at index `2` (sender) and index `4` (receiver); resolved explicitly |
| Unknown source / destination accounts | `0` / `0` | All `{bank_id}-{account}` keys match `HI-Small_accounts.csv` |
| Cross-currency rows (`Receiving != Payment`) | `72,170` | Uses `Amount Paid` + `Payment Currency` mapped to ISO codes for `amount_usd` |
| Accounts CSV rows / unique `{Bank ID}-{Account}` | `518,581` / `518,581` | `518,573` unique raw `Account Number` strings (`8` cross-bank collisions resolved) |
| Unique legal entities (`Entity ID`) | `166,207` | From `HI-Small_accounts.csv` |
| Pattern blocks (`HI-Small_Patterns.txt`) | `370` (`3,209` tx lines) | `FAN-OUT` (48), `CYCLE` (54), `GATHER-SCATTER` (51), `STACK` (43), `RANDOM` (41), `BIPARTITE` (49), `FAN-IN` (40), `SCATTER-GATHER` (44) |
| Date range | `2022-09-01 00:00` – `2022-09-18 16:18` | `18`-day span |
| Amount Paid range | `1e-06` – `1,046,302,363,293.48` | Across `15` currencies and `7` payment formats (`ACH`, `Bitcoin`, `Cash`, `Cheque`, `Credit Card`, `Reinvestment`, `Wire`) |

---

## 2. Original Class Distribution & Imbalance

| Class (`Is Laundering`) | Count | Share |
|---|---:|---:|
| Positive (`1` — Laundering) | `5,177` | `0.1019%` |
| Negative (`0` — Normal) | `5,073,168` | `99.8981%` |
| **Imbalance Ratio** | **`979.9 : 1`** | Extreme rare-event regime |

---

## 3. Data Cleaning & Leakage Controls
- **No silent row deletion:** All `5,078,345` rows are validated and accounted for before sampling.
- **Collision-safe account IDs:** Stripping leading zeros from `From Bank` / `To Bank` (`03208 -> 3208`) and forming `{bank_id}-{account}` guarantees `518,581` collision-free nodes matching `HI-Small_accounts.csv`.
- **Currency normalization:** IBM descriptive currency names (`US Dollar`, `Euro`, `Yen`, `Rupee`, etc.) are mapped to ISO codes prior to `FX_TO_USD` multiplication.
- **Label separation:** Ground-truth `Is Laundering` and `HI-Small_Patterns.txt` references are strictly separated from rule-based risk scores, detector outputs, and ML input features.
