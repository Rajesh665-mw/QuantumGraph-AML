# IBM AML HI-Small Dataset Schema & Mapping

> **Source Files Discovered (Read-Only):**
> - `datasets/ibm_aml/HI-Small_Trans.csv` — `475,664,283` bytes (`5,078,345` rows, UTF-8 CSV)
> - `datasets/ibm_aml/HI-Small_accounts.csv` — `34,053,187` bytes (`518,581` rows, UTF-8 CSV)
> - `datasets/ibm_aml/HI-Small_Patterns.txt` — `323,844` bytes (`370` laundering blocks, `3,209` transaction lines)

---

## 1. Critical Schema Findings from Phase 1 Inspection

1. **Duplicate Header Column (`Account` appears twice in `HI-Small_Trans.csv`):**
   - Raw header: `['Timestamp', 'From Bank', 'Account', 'To Bank', 'Account', 'Amount Received', 'Receiving Currency', 'Amount Paid', 'Payment Currency', 'Payment Format', 'Is Laundering']`.
   - Column index `2` (`Account` following `From Bank`) is the **sender account** (`source_account`).
   - Column index `4` (`Account` following `To Bank`) is the **receiver account** (`destination_account`).
   - Reading via `csv.reader` header validation + positional `names=[...]` prevents pandas from silently overwriting or mangling duplicate names, while also supporting pandas-mangled `Account.1` in synthetic test fixtures.
2. **Cross-Bank Account Number Collisions (`HI-Small_accounts.csv`):**
   - `518,581` account rows contain `518,573` unique `Account Number` strings (`8` account numbers appear twice under **different** `Bank ID` and `Entity ID` values, e.g., `80A7FD400` in Bank `28248` and Bank `27755`).
   - Bank IDs in `HI-Small_Trans.csv` are zero-padded strings (`'010'`, `'03208'`), whereas `Bank ID` in `HI-Small_accounts.csv` is unpadded integer strings (`'28248'`, `'210'`).
   - **Canonical Account Identifier:** Strip leading zeros from bank ID (`b.lstrip('0') or '0'`) and form `{bank_id}-{account_number}` (e.g., `3208-8000F4580`). This guarantees `100%` unique account nodes and exact joins across `HI-Small_Trans.csv`, `HI-Small_accounts.csv`, and `HI-Small_Patterns.txt`.
3. **Full-Name Currency Strings:**
   - Currencies use descriptive names (`US Dollar`, `Euro`, `Yen`, `Rupee`, `Yuan`, `Swiss Franc`, `UK Pound`, `Canadian Dollar`, `Australian Dollar`, `Mexican Peso`, `Brazil Real`, `Ruble`, `Saudi Riyal`, `Shekel`, `Bitcoin`) rather than 3-letter ISO codes.
   - Mapped to ISO codes (`USD`, `EUR`, `JPY`, `INR`, `CNY`, `CHF`, `GBP`, `CAD`, `AUD`, `MXN`, `BRL`, `RUB`, `SAR`, `ILS`, `BTC`) before applying `FX_TO_USD` to compute `amount_usd`.
4. **Cross-Currency Transactions:**
   - `72,170` of `5,078,345` transactions have `Receiving Currency != Payment Currency`. We use `Amount Paid` + `Payment Currency` as the primary outgoing transfer amount (`amount`, `currency`), while preserving `amount_received` and `receiving_currency` metadata when helpful.

---

## 2. `HI-Small_Trans.csv` Column Mapping

| Pos | Original Header | Internal Raw Name | Normalized Schema Name | Type | Required | Validation Rule / Meaning |
|---:|---|---|---|---|---|---|
| 0 | `Timestamp` | `Timestamp` | `timestamp` | `datetime64` | Yes | Format `%Y/%m/%d %H:%M`; must parse cleanly (`2022-09-01` – `2022-09-18`) |
| 1 | `From Bank` | `From Bank` | `sender_bank` | `str` | Optional (`BANK<id>` / lookup) | Origin bank code (normalized by stripping leading zeros; enriched with `Bank Name` from accounts CSV) |
| 2 | `Account` *(1st)* | `source_account` | `sender_account` | `str` | Yes | Composite `{bank_id}-{account}` to prevent cross-bank collisions |
| 3 | `To Bank` | `To Bank` | `receiver_bank` | `str` | Optional (`BANK<id>` / lookup) | Destination bank code (normalized + enriched with `Bank Name`) |
| 4 | `Account` *(2nd)* | `destination_account` | `receiver_account` | `str` | Yes | Composite `{bank_id}-{account}` |
| 5 | `Amount Received` | `Amount Received` | *(metadata / audit)* | `float64` | No | Value credited to receiver in `Receiving Currency` |
| 6 | `Receiving Currency` | `Receiving Currency` | *(metadata / audit)* | `str` | No | Currency received (`72,170` cross-currency rows) |
| 7 | `Amount Paid` | `Amount Paid` | `amount` | `float64` | Yes | Must be finite and `> 0` (`1e-6` to `1.046e12`) |
| 8 | `Payment Currency` | `Payment Currency` | `currency` | `str` | Yes | Mapped from full name (e.g. `US Dollar`) to ISO (`USD`) for `amount_usd` |
| 9 | `Payment Format` | `Payment Format` | `payment_method` | `str` | Yes | `ACH`, `Bitcoin`, `Cash`, `Cheque`, `Credit Card`, `Reinvestment`, `Wire` |
| 10 | `Is Laundering` | `Is Laundering` | `is_suspicious` | `int` (`0`/`1`) | Yes | Ground-truth binary label (`5,177` positives / `5,073,168` negatives, `0.1019%` prevalence) |
| — | *(generated)* | `row_index` | `transaction_id` | `str` | Yes | Deterministic `IBM{row_idx:08d}` preserving raw CSV row traceability |
| — | *(derived)* | — | `amount_usd` | `float64` | Yes | `amount * FX_TO_USD[iso_currency]` (indicative FX conversion) |

---

## 3. `HI-Small_accounts.csv` Column Mapping

| Original Header | Type | Meaning | Relationship |
|---|---|---|---|
| `Bank Name` | `str` | Human-readable bank name (e.g. `Portugal Bank #4507`) | Enriches `sender_bank` / `receiver_bank` display |
| `Bank ID` | `str` (int) | Unpadded bank identifier (e.g. `331579`) | Joins to normalized `From Bank` / `To Bank` |
| `Account Number` | `str` | Hex-like account identifier (`80B779D80`) | Paired with `Bank ID` -> `{Bank ID}-{Account Number}` |
| `Entity ID` | `str` | Legal entity owning one or more accounts (`166,207` unique) | Metadata for entity-level grouping |
| `Entity Name` | `str` | Legal entity label (e.g. `Corporation #33520`) | Descriptive entity metadata |

---

## 4. `HI-Small_Patterns.txt` Structure & Relationships

- Organized as `370` blocks delimited by:
  - `BEGIN LAUNDERING ATTEMPT - <PATTERN_TYPE>: <optional description>`
  - CSV transaction rows matching `HI-Small_Trans.csv` columns (`3,209` rows total across blocks)
  - `END LAUNDERING ATTEMPT - <PATTERN_TYPE>`
- **8 IBM Pattern Types:** `FAN-OUT` (`48`), `CYCLE` (`54`), `GATHER-SCATTER` (`51`), `STACK` (`43`), `RANDOM` (`41`), `BIPARTITE` (`49`), `FAN-IN` (`40`), `SCATTER-GATHER` (`44`).
- **Leakage Rule:** Ground-truth pattern tags from `HI-Small_Patterns.txt` are **strictly excluded from model input features** and used only for post-hoc pattern-detector comparison and auditability.
