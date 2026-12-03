import pandas as pd
import pytest

from app.data.generator import generate_transactions
from app.data.providers import IBMAmlDataProvider, SyntheticDataProvider, build_provider
from app.schemas.transaction import REQUIRED_COLUMNS, normalize_transactions


def test_generation_is_reproducible():
    a = generate_transactions(1500, 200, seed=3)
    b = generate_transactions(1500, 200, seed=3)
    pd.testing.assert_frame_equal(a, b)
    assert a.transaction_id.is_unique


def test_dataset_shape_and_labels(provider):
    df = provider.load_transactions()
    assert len(df) == 4000
    assert set(REQUIRED_COLUMNS) <= set(df.columns) and "amount_usd" in df.columns
    assert 0.03 < df.is_suspicious.mean() < 0.2
    assert df.currency.nunique() > 3 and df.payment_method.nunique() > 3
    assert df.timestamp.is_monotonic_increasing


def test_provider_statistics_and_accounts(provider):
    stats = provider.get_dataset_statistics()
    assert stats["is_synthetic"] and stats["n_transactions"] == 4000
    accts = provider.get_accounts()
    assert accts.account_id.is_unique and {"account_id", "bank"} <= set(accts.columns)


def test_normalize_rejects_missing_columns():
    with pytest.raises(ValueError):
        normalize_transactions(pd.DataFrame({"transaction_id": ["a"]}))


def test_ibm_adapter_maps_to_standard_schema(tmp_path):
    csv = tmp_path / "ibm.csv"
    csv.write_text("Timestamp,From Bank,Account,To Bank,Account.1,Amount Received,Receiving Currency,Amount Paid,Payment Currency,Payment Format,Is Laundering\n"
                   "2022/09/01 00:20,10,8000EBD30,10,8000EBD30,3697.34,US Dollar,3697.34,US Dollar,Reinvestment,0\n"
                   "2022/09/01 00:21,3208,8000F4580,1,8000F5340,0.01,US Dollar,0.01,US Dollar,Cheque,1\n")
    df = IBMAmlDataProvider(path=csv).load_transactions()
    assert set(REQUIRED_COLUMNS) <= set(df.columns) and len(df) == 2
    assert df.is_suspicious.tolist() == [0, 1] and df.sender_account.iloc[1] == "3208-8000F4580"
    assert df.currency.tolist() == ["USD", "USD"]


def test_ibm_duplicate_columns_validation_and_sampling(tmp_path):
    from app.data.ibm_loader import inspect_ibm_header, load_ibm_dataset

    # Literal duplicate 'Account' header matching real HI-Small_Trans.csv
    lines = ["Timestamp,From Bank,Account,To Bank,Account,Amount Received,Receiving Currency,Amount Paid,Payment Currency,Payment Format,Is Laundering"]
    for i in range(40):
        lbl = 1 if i < 6 else 0
        cur = "Yen" if i % 2 == 0 else "Euro"
        lines.append(f"2022/09/01 00:{i:02d},010,A{i},020,B{i},1000.0,{cur},1000.0,{cur},Wire,{lbl}")
    # Add 1 exact duplicate row and 1 invalid negative amount row
    lines.append("2022/09/01 00:00,010,A0,020,B0,1000.0,Yen,1000.0,Yen,Wire,1")
    lines.append("2022/09/01 00:55,010,A99,020,B99,-5.0,Euro,-5.0,Euro,ACH,0")

    csv_path = tmp_path / "HI-Small_Trans.csv"
    csv_path.write_text("\n".join(lines), encoding="utf-8")

    hdr = inspect_ibm_header(csv_path)
    assert hdr["duplicate_columns"] == ["Account"]

    res = load_ibm_dataset(csv_path, sample_size=20, sampling_strategy="positive_preserving", chunk_size=15, seed=42, use_cache=False)
    vr, sr, df = res["validation_report"], res["sampling_report"], res["df"]
    assert vr["total_rows_examined"] == 42 and vr["invalid_rows"] == 1 and vr["duplicate_rows"] == 1
    assert vr["non_positive_amounts"] == 1
    assert sr["sample_total_rows"] == 20 and sr["sample_positive_count"] == 7
    assert set(df["currency"]) <= {"JPY", "EUR"}
    assert df["sender_account"].str.startswith("10-").all() and df["receiver_account"].str.startswith("20-").all()

    strat = load_ibm_dataset(csv_path, sample_size=20, sampling_strategy="stratified", chunk_size=15, seed=42, use_cache=False)
    assert strat["sampling_report"]["sample_total_rows"] == 20 and strat["sampling_report"]["sample_positive_count"] <= 4

    temp = load_ibm_dataset(csv_path, sample_size=15, sampling_strategy="temporal_head", chunk_size=15, seed=42, use_cache=False)
    assert len(temp["df"]) == 15


def test_ibm_real_files_header_and_patterns_if_present():
    from pathlib import Path
    from app.data.ibm_loader import inspect_ibm_header, load_ibm_patterns
    from app.core.config import settings

    trans = settings.resolve(settings.ibm_aml_path)
    if not trans.exists():
        return
    hdr = inspect_ibm_header(trans)
    assert hdr["duplicate_columns"] == ["Account"] and len(hdr["raw_header"]) == 11
    pats = load_ibm_patterns(settings.resolve(settings.ibm_patterns_path))
    assert pats["available"] and pats["block_count"] == 370


def test_ibm_adapter_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        IBMAmlDataProvider(path=tmp_path / "nope.csv").load_transactions()


def test_mode_switch():
    assert isinstance(build_provider("synthetic"), SyntheticDataProvider)
    assert isinstance(build_provider("ibm_aml"), IBMAmlDataProvider)
    with pytest.raises(ValueError):
        build_provider("bogus")
