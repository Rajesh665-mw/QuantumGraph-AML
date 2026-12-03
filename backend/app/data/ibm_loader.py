"""Memory-conscious streaming loader, validator, and sampler for IBM AML HI-Small files."""
from __future__ import annotations

import csv
import hashlib
import os
import time
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import psutil

from app.core.config import FX_TO_USD, IBM_CURRENCY_TO_ISO, settings
from app.schemas.transaction import normalize_transactions

EXPECTED_RAW_HEADER = [
    "Timestamp", "From Bank", "Account", "To Bank", "Account",
    "Amount Received", "Receiving Currency", "Amount Paid",
    "Payment Currency", "Payment Format", "Is Laundering",
]
INTERNAL_RAW_NAMES = [
    "Timestamp", "From Bank", "source_account", "To Bank", "destination_account",
    "Amount Received", "Receiving Currency", "Amount Paid",
    "Payment Currency", "Payment Format", "Is Laundering",
]


def _norm_bank(val: str) -> str:
    s = str(val).strip()
    stripped = s.lstrip("0")
    return stripped if stripped else "0"


def inspect_ibm_header(path: Path) -> dict:
    """Read only row 0 of the CSV, explicitly detecting duplicate column names in original order."""
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError(f"Empty IBM AML CSV file: {path}")
    counts = Counter(header)
    dups = [col for col, cnt in counts.items() if cnt > 1]
    # Accept either duplicate 'Account' (real HI-Small_Trans.csv) or pandas-mangled 'Account.1'
    normalized_hdr = list(header)
    if len(normalized_hdr) >= 5 and normalized_hdr[2] == "Account" and normalized_hdr[4] == "Account.1":
        normalized_hdr[4] = "Account"
    missing = [c for c in EXPECTED_RAW_HEADER if c not in normalized_hdr]
    if missing or len(header) < len(EXPECTED_RAW_HEADER):
        raise ValueError(f"Unexpected IBM AML layout, missing/misaligned columns: {missing} (got {header})")
    return dict(
        raw_header=header,
        duplicate_columns=dups,
        internal_names=INTERNAL_RAW_NAMES,
        file_size_bytes=path.stat().st_size,
    )


def load_ibm_accounts(path: Path | None) -> dict:
    """Load HI-Small_accounts.csv and build collision-free '{bank_id}-{account}' lookups."""
    if not path or not path.exists():
        return dict(available=False, total_rows=0, unique_accounts=0, unique_entities=0, bank_names={}, entities={}, account_set=set())
    df = pd.read_csv(
        path,
        dtype={"Bank Name": str, "Bank ID": str, "Account Number": str, "Entity ID": str, "Entity Name": str},
    )
    bank_id = df["Bank ID"].map(_norm_bank)
    acct_id = bank_id + "-" + df["Account Number"].astype(str).str.strip()
    bank_names = dict(zip(acct_id, df["Bank Name"].astype(str)))
    entities = dict(zip(acct_id, zip(df["Entity ID"].astype(str), df["Entity Name"].astype(str))))
    return dict(
        available=True,
        total_rows=int(len(df)),
        unique_accounts=int(acct_id.nunique()),
        unique_entities=int(df["Entity ID"].nunique()),
        bank_names=bank_names,
        entities=entities,
        account_set=set(acct_id.tolist()),
    )


def load_ibm_patterns(path: Path | None) -> dict:
    """Parse HI-Small_Patterns.txt blocks without storing anything into model features."""
    if not path or not path.exists():
        return dict(available=False, blocks=[], block_count=0, by_type={}, txn_sig_to_type={})
    blocks = []
    by_type = Counter()
    txn_sig_to_type = {}
    cur = None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("BEGIN LAUNDERING ATTEMPT - "):
                rest = line.replace("BEGIN LAUNDERING ATTEMPT - ", "", 1)
                ptype = rest.split(":")[0].strip()
                cur = dict(pattern_id=f"IBM-PAT-{len(blocks) + 1:04d}", pattern_type=ptype, header=rest, accounts=set(), tx_rows=[])
                by_type[ptype] += 1
            elif line.startswith("END LAUNDERING ATTEMPT"):
                if cur is not None:
                    cur["accounts"] = sorted(cur["accounts"])
                    cur["transaction_count"] = len(cur["tx_rows"])
                    blocks.append(dict(
                        pattern_id=cur["pattern_id"],
                        pattern_type=cur["pattern_type"],
                        header=cur["header"],
                        accounts=cur["accounts"],
                        transaction_count=cur["transaction_count"],
                    ))
                    cur = None
            elif cur is not None:
                parts = line.split(",")
                if len(parts) >= 10:
                    ts, fb, sa, tb, da = parts[0], _norm_bank(parts[1]), parts[2], _norm_bank(parts[3]), parts[4]
                    src, dst = f"{fb}-{sa}", f"{tb}-{da}"
                    amt = parts[7]
                    cur["accounts"].update([src, dst])
                    cur["tx_rows"].append((ts, src, dst, amt))
                    txn_sig_to_type[(ts, src, dst, amt)] = cur["pattern_type"]
    return dict(
        available=True,
        blocks=blocks,
        block_count=len(blocks),
        by_type=dict(by_type),
        txn_sig_to_type=txn_sig_to_type,
    )


def _reservoir_merge(buf_df: pd.DataFrame | None, buf_u: np.ndarray | None, new_df: pd.DataFrame, k: int, rng: np.random.Generator):
    """Keep the k rows with smallest uniform random keys (single-pass exact uniform reservoir sample)."""
    if len(new_df) == 0 or k <= 0:
        return buf_df, buf_u
    new_u = rng.random(len(new_df))
    if buf_df is None:
        if len(new_df) <= k:
            return new_df, new_u
        idx = np.argpartition(new_u, k)[:k]
        return new_df.iloc[idx].reset_index(drop=True), new_u[idx]
    comb_df = pd.concat([buf_df, new_df], ignore_index=True)
    comb_u = np.concatenate([buf_u, new_u])
    if len(comb_u) > k:
        idx = np.argpartition(comb_u, k)[:k]
        return comb_df.iloc[idx].reset_index(drop=True), comb_u[idx]
    return comb_df, comb_u


def _normalize_ibm_chunk(chunk: pd.DataFrame, row_offset: int, acct_info: dict) -> pd.DataFrame:
    fb = chunk["From Bank"].map(_norm_bank)
    tb = chunk["To Bank"].map(_norm_bank)
    src = fb + "-" + chunk["source_account"].astype(str).str.strip()
    dst = tb + "-" + chunk["destination_account"].astype(str).str.strip()
    bank_lookup = acct_info.get("bank_names") or {}
    sender_bank = src.map(bank_lookup).fillna("BANK" + fb)
    receiver_bank = dst.map(bank_lookup).fillna("BANK" + tb)

    iso_cur = chunk["Payment Currency"].astype(str).map(IBM_CURRENCY_TO_ISO).fillna(chunk["Payment Currency"].astype(str))
    tx_ids = [f"IBM{row_offset + i:08d}" for i in range(len(chunk))]
    out = pd.DataFrame({
        "transaction_id": tx_ids,
        "timestamp": chunk["Timestamp"],
        "sender_account": src.to_numpy(),
        "receiver_account": dst.to_numpy(),
        "sender_bank": sender_bank.to_numpy(),
        "receiver_bank": receiver_bank.to_numpy(),
        "amount": chunk["Amount Paid"].to_numpy(),
        "currency": iso_cur.to_numpy(),
        "payment_method": chunk["Payment Format"].astype(str).to_numpy(),
        "is_suspicious": chunk["Is Laundering"].to_numpy(),
    })
    return normalize_transactions(out)


def load_ibm_dataset(
    trans_path: Path,
    accounts_path: Path | None = None,
    patterns_path: Path | None = None,
    sample_size: int | None = None,
    sampling_strategy: str | None = None,
    neg_pos_ratio: int | None = None,
    chunk_size: int | None = None,
    seed: int | None = None,
    use_cache: bool = True,
) -> dict:
    """Stream-validate HI-Small_Trans.csv, sample cleanly without full-table copies, and normalize."""
    if not trans_path.exists():
        raise FileNotFoundError(
            f"IBM AML file not found at {trans_path}. Place HI-Small_Trans.csv in datasets/ibm_aml/."
        )

    sample_size = int(sample_size or settings.ibm_sample_size)
    sampling_strategy = (sampling_strategy or settings.ibm_sampling_strategy).lower()
    neg_pos_ratio = int(neg_pos_ratio or settings.ibm_neg_pos_ratio)
    chunk_size = int(chunk_size or settings.ibm_chunk_size)
    seed = settings.random_seed if seed is None else int(seed)

    if sampling_strategy not in {"positive_preserving", "stratified", "temporal_head", "negative_downsample"}:
        raise ValueError(f"Unknown sampling_strategy: {sampling_strategy}")

    st = trans_path.stat()
    cache_key = hashlib.sha256(
        f"{trans_path.resolve()}|{st.st_size}|{st.st_mtime_ns}|{sample_size}|{sampling_strategy}|{neg_pos_ratio}|{seed}".encode()
    ).hexdigest()[:14]
    cache_path = settings.artifacts_path / f"ibm_cache_{cache_key}.joblib"
    if use_cache and cache_path.exists():
        try:
            cached = joblib.load(cache_path)
            cached["from_cache"] = True
            return cached
        except Exception:  # noqa: BLE001
            pass

    t_start = time.perf_counter()
    proc = psutil.Process(os.getpid())
    rss_peak_mb = proc.memory_info().rss / (1024 * 1024)
    header_info = inspect_ibm_header(trans_path)
    acct_info = load_ibm_accounts(accounts_path)
    pat_info = load_ibm_patterns(patterns_path)
    acct_set = acct_info["account_set"]

    rng = np.random.default_rng(seed)
    pos_frames: list[pd.DataFrame] = []
    neg_buf: pd.DataFrame | None = None
    neg_u: np.ndarray | None = None
    temp_frames: list[pd.DataFrame] = []
    temp_count = 0

    total_rows = 0
    valid_rows = 0
    invalid_rows = 0
    non_pos_amt = 0
    bad_ts = 0
    dup_rows = 0
    unknown_src = 0
    unknown_dst = 0
    cross_cur = 0
    orig_pos = 0
    orig_neg = 0
    null_counts: Counter = Counter()
    currencies: set[str] = set()
    formats: set[str] = set()
    date_min: pd.Timestamp | None = None
    date_max: pd.Timestamp | None = None
    amt_min = float("inf")
    amt_max = float("-inf")
    hash_chunks: list[np.ndarray] = []

    # Negative buffer cap for single-pass sampling: enough for all strategies
    neg_cap = sample_size if sampling_strategy in ("positive_preserving", "stratified") else min(sample_size, 150_000)

    reader = pd.read_csv(
        trans_path,
        chunksize=chunk_size,
        header=0,
        names=INTERNAL_RAW_NAMES,
        dtype={
            "From Bank": str,
            "source_account": str,
            "To Bank": str,
            "destination_account": str,
            "Receiving Currency": str,
            "Payment Currency": str,
            "Payment Format": str,
        },
        na_filter=True,
    )

    row_cursor = 0
    for chunk in reader:
        n_chunk = len(chunk)
        total_rows += n_chunk
        for col, cnt in chunk.isna().sum().items():
            if cnt:
                null_counts[col] += int(cnt)

        # Fast vectorized duplicate row tracking using 64-bit hashes (single final merge)
        hashes = pd.util.hash_pandas_object(chunk, index=False).to_numpy(dtype=np.uint64)
        uniq_h = np.unique(hashes)
        dup_rows += len(hashes) - len(uniq_h)
        hash_chunks.append(uniq_h)

        ts = pd.to_datetime(chunk["Timestamp"], format="%Y/%m/%d %H:%M", errors="coerce")
        if ts.isna().all() and len(chunk) > 0:
            ts = pd.to_datetime(chunk["Timestamp"], errors="coerce")
        amt = pd.to_numeric(chunk["Amount Paid"], errors="coerce")
        lbl = pd.to_numeric(chunk["Is Laundering"], errors="coerce")

        bad_ts_mask = ts.isna()
        bad_amt_mask = amt.isna() | (amt <= 0)
        bad_id_mask = chunk["source_account"].isna() | chunk["destination_account"].isna()
        bad_lbl_mask = ~lbl.isin([0, 1])
        valid_mask = ~(bad_ts_mask | bad_amt_mask | bad_id_mask | bad_lbl_mask)

        bad_ts += int(bad_ts_mask.sum())
        non_pos_amt += int((amt <= 0).sum())
        invalid_rows += int((~valid_mask).sum())
        valid_rows += int(valid_mask.sum())

        v = chunk.loc[valid_mask].copy()
        v["_row_id"] = np.arange(row_cursor, row_cursor + n_chunk)[valid_mask.to_numpy()]
        row_cursor += n_chunk

        if len(v) == 0:
            continue

        if acct_set:
            fb_norm = v["From Bank"].str.strip().str.lstrip("0").replace("", "0") + "-" + v["source_account"].str.strip()
            tb_norm = v["To Bank"].str.strip().str.lstrip("0").replace("", "0") + "-" + v["destination_account"].str.strip()
            unknown_src += int((~fb_norm.isin(acct_set)).sum())
            unknown_dst += int((~tb_norm.isin(acct_set)).sum())

        cross_cur += int((v["Receiving Currency"] != v["Payment Currency"]).sum())
        currencies.update(v["Payment Currency"].dropna().unique().tolist())
        formats.update(v["Payment Format"].dropna().unique().tolist())

        ts_v = ts.loc[valid_mask]
        c_min, c_max = ts_v.min(), ts_v.max()
        date_min = c_min if date_min is None or c_min < date_min else date_min
        date_max = c_max if date_max is None or c_max > date_max else date_max
        amt_v = amt.loc[valid_mask]
        amt_min = min(amt_min, float(amt_v.min()))
        amt_max = max(amt_max, float(amt_v.max()))

        y_v = lbl.loc[valid_mask].astype(int)
        pos_mask = (y_v == 1).to_numpy()
        n_pos_c = int(pos_mask.sum())
        n_neg_c = len(v) - n_pos_c
        orig_pos += n_pos_c
        orig_neg += n_neg_c

        if sampling_strategy == "temporal_head":
            if temp_count < sample_size:
                need = sample_size - temp_count
                take = v.iloc[:need]
                temp_frames.append(take)
                temp_count += len(take)
        else:
            if n_pos_c > 0:
                pos_frames.append(v.iloc[pos_mask])
            if n_neg_c > 0 and neg_cap > 0:
                neg_buf, neg_u = _reservoir_merge(neg_buf, neg_u, v.iloc[~pos_mask], neg_cap, rng)

        rss_peak_mb = max(rss_peak_mb, proc.memory_info().rss / (1024 * 1024))
        del chunk, v

    if hash_chunks:
        all_uniq = np.concatenate(hash_chunks)
        dup_rows += len(all_uniq) - len(np.unique(all_uniq))
        del all_uniq, hash_chunks

    # Assemble chosen sample according to documented sampling strategy
    if sampling_strategy == "temporal_head":
        raw_sample = pd.concat(temp_frames, ignore_index=True) if temp_frames else pd.DataFrame(columns=INTERNAL_RAW_NAMES + ["_row_id"])
    else:
        all_pos = pd.concat(pos_frames, ignore_index=True) if pos_frames else pd.DataFrame(columns=INTERNAL_RAW_NAMES + ["_row_id"])
        all_neg = neg_buf if neg_buf is not None else pd.DataFrame(columns=INTERNAL_RAW_NAMES + ["_row_id"])
        if sampling_strategy == "stratified":
            orig_prev = orig_pos / max(valid_rows, 1)
            n_target = min(sample_size, valid_rows)
            n_pos_target = min(len(all_pos), max(1, int(round(n_target * orig_prev)))) if orig_pos > 0 else 0
            n_neg_target = min(len(all_neg), max(0, n_target - n_pos_target))
            pos_take = all_pos.sample(n=n_pos_target, random_state=seed) if n_pos_target < len(all_pos) else all_pos
            neg_take = all_neg.sample(n=n_neg_target, random_state=seed) if n_neg_target < len(all_neg) else all_neg
            raw_sample = pd.concat([pos_take, neg_take], ignore_index=True)
        elif sampling_strategy == "negative_downsample":
            n_neg_target = min(len(all_neg), max(1, len(all_pos) * neg_pos_ratio), max(0, sample_size - len(all_pos)) if sample_size > len(all_pos) else len(all_pos) * neg_pos_ratio)
            neg_take = all_neg.sample(n=n_neg_target, random_state=seed) if n_neg_target < len(all_neg) else all_neg
            raw_sample = pd.concat([all_pos, neg_take], ignore_index=True)
        else:  # positive_preserving
            n_pos_target = min(len(all_pos), max(1, sample_size // 2)) if len(all_pos) > sample_size else len(all_pos)
            pos_take = all_pos.sample(n=n_pos_target, random_state=seed) if n_pos_target < len(all_pos) else all_pos
            n_neg_target = min(len(all_neg), max(0, sample_size - len(pos_take)))
            neg_take = all_neg.sample(n=n_neg_target, random_state=seed) if n_neg_target < len(all_neg) else all_neg
            raw_sample = pd.concat([pos_take, neg_take], ignore_index=True)

    # Normalize sampled DataFrame into standard schema (preserving original row indices as transaction_id)
    if len(raw_sample):
        row_ids = raw_sample["_row_id"].to_numpy()
        fb = raw_sample["From Bank"].map(_norm_bank)
        tb = raw_sample["To Bank"].map(_norm_bank)
        src = fb + "-" + raw_sample["source_account"].astype(str).str.strip()
        dst = tb + "-" + raw_sample["destination_account"].astype(str).str.strip()
        bank_lookup = acct_info.get("bank_names") or {}
        sender_bank = src.map(bank_lookup).astype("object").fillna("BANK" + fb) if bank_lookup else ("BANK" + fb)
        receiver_bank = dst.map(bank_lookup).astype("object").fillna("BANK" + tb) if bank_lookup else ("BANK" + tb)
        iso_cur = raw_sample["Payment Currency"].astype(str).map(IBM_CURRENCY_TO_ISO).astype("object").fillna(raw_sample["Payment Currency"].astype(str))
        df_std = normalize_transactions(pd.DataFrame({
            "transaction_id": [f"IBM{int(r):08d}" for r in row_ids],
            "timestamp": raw_sample["Timestamp"].to_numpy(),
            "sender_account": src.to_numpy(),
            "receiver_account": dst.to_numpy(),
            "sender_bank": sender_bank.to_numpy(),
            "receiver_bank": receiver_bank.to_numpy(),
            "amount": raw_sample["Amount Paid"].to_numpy(),
            "currency": iso_cur.to_numpy(),
            "payment_method": raw_sample["Payment Format"].astype(str).to_numpy(),
            "is_suspicious": raw_sample["Is Laundering"].to_numpy(),
        }))
    else:
        df_std = normalize_transactions(pd.DataFrame(columns=[
            "transaction_id", "timestamp", "sender_account", "receiver_account",
            "sender_bank", "receiver_bank", "amount", "currency", "payment_method", "is_suspicious",
        ]))

    rss_peak_mb = max(rss_peak_mb, proc.memory_info().rss / (1024 * 1024))
    elapsed_s = round(time.perf_counter() - t_start, 2)

    s_pos = int((df_std["is_suspicious"] == 1).sum())
    s_neg = int((df_std["is_suspicious"] == 0).sum())
    orig_prev = orig_pos / max(valid_rows, 1)
    samp_prev = s_pos / max(len(df_std), 1)

    validation_report = dict(
        source_file=str(trans_path),
        file_size_bytes=header_info["file_size_bytes"],
        raw_header=header_info["raw_header"],
        duplicate_columns_detected=header_info["duplicate_columns"],
        total_rows_examined=int(total_rows),
        valid_rows=int(valid_rows),
        invalid_rows=int(invalid_rows),
        duplicate_rows=int(dup_rows),
        missing_values=dict(null_counts),
        non_positive_amounts=int(non_pos_amt),
        invalid_timestamps=int(bad_ts),
        unknown_source_accounts=int(unknown_src),
        unknown_destination_accounts=int(unknown_dst),
        cross_currency_rows=int(cross_cur),
        accounts_file_available=acct_info["available"],
        accounts_total_rows=acct_info["total_rows"],
        accounts_unique=acct_info["unique_accounts"],
        entities_unique=acct_info["unique_entities"],
        patterns_file_available=pat_info["available"],
        pattern_blocks_count=pat_info["block_count"],
        pattern_blocks_by_type=pat_info["by_type"],
        original_positive_count=int(orig_pos),
        original_negative_count=int(orig_neg),
        original_prevalence=round(orig_prev, 6),
        imbalance_ratio=round(orig_neg / max(orig_pos, 1), 1),
        date_min=date_min.isoformat() if date_min is not None else None,
        date_max=date_max.isoformat() if date_max is not None else None,
        amount_min=None if amt_min == float("inf") else float(amt_min),
        amount_max=None if amt_max == float("-inf") else float(amt_max),
        currencies=sorted(currencies),
        payment_formats=sorted(formats),
        memory_peak_mb=round(rss_peak_mb, 2),
        processing_seconds=elapsed_s,
    )

    sampling_report = dict(
        strategy=sampling_strategy,
        seed=seed,
        requested_sample_size=sample_size,
        chunk_size=chunk_size,
        original_positive_count=int(orig_pos),
        original_negative_count=int(orig_neg),
        original_prevalence=round(orig_prev, 6),
        sample_total_rows=int(len(df_std)),
        sample_positive_count=s_pos,
        sample_negative_count=s_neg,
        sample_prevalence=round(samp_prev, 6),
        note=(
            "Positive-preserving sample retains laundering events for detector/training signal; do NOT interpret balanced sample prevalence as operational production alert rate."
            if sampling_strategy in ("positive_preserving", "negative_downsample")
            else "Sample preserves natural IBM HI-Small temporal/stratified prevalence."
        ),
    )

    out = dict(
        df=df_std,
        validation_report=validation_report,
        sampling_report=sampling_report,
        ibm_patterns=pat_info["blocks"],
        from_cache=False,
    )
    if use_cache and total_rows > 10_000:
        try:
            joblib.dump(out, cache_path, compress=3)
        except Exception:  # noqa: BLE001
            pass
    return out
