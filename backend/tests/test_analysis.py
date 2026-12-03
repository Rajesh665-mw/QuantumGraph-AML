import numpy as np

from app.core.config import PATTERN_CFG as C


def test_pattern_detectors_cover_all_types(ctx):
    types = {p["pattern_type"] for p in ctx.patterns}
    assert {"fan_in", "fan_out", "layering", "circular", "rapid_movement", "structuring"} <= types
    for p in ctx.patterns:
        assert {"pattern_id", "accounts", "transactions", "risk_score", "explanation", "confidence"} <= set(p)
        assert 0 <= p["risk_score"] <= 100 and 0 <= p["confidence"] <= 1


def test_detectors_recover_injected_patterns(ctx):
    flagged = {t for p in ctx.patterns if p["risk_score"] >= C["flagged_pattern_risk"] for t in p["transactions"]}
    lab = set(ctx.df.loc[ctx.df.is_suspicious == 1, "transaction_id"])
    assert len(flagged & lab) / len(lab) > 0.8
    assert len(flagged & lab) / len(flagged) > 0.8


def test_recurring_payroll_is_discounted(ctx):
    rec = [p for p in ctx.patterns if p["pattern_type"] == "fan_out" and p["details"]["recurring_fraction"] >= 0.5]
    assert rec and all(p["risk_score"] < C["flagged_pattern_risk"] for p in rec)


def test_risk_scores_bounded_and_ordered(ctx):
    s = ctx.risk.account_score
    assert s.between(0, 100).all() and ctx.df.risk_score.between(0, 100).all()
    assert set(ctx.risk.account_level.unique()) <= {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    top = ctx.risk.account_detail(s.idxmax())
    assert top["risk_level"] in {"HIGH", "CRITICAL"} and top["reasons"]
    assert all(set(c) >= {"key", "value", "contribution"} for c in top["components"])


def test_risk_separates_labelled_suspicious(ctx):
    from sklearn.metrics import roc_auc_score
    assert roc_auc_score(ctx.df.is_suspicious, ctx.df.risk_score) > 0.9


def test_account_features_consistent(ctx):
    a = ctx.acc
    assert (a.tx_count == a.in_count + a.out_count).all()
    assert np.isclose(a.total_in.sum(), a.total_out.sum())


def test_burst_and_empty_pattern_edge_cases():
    import pandas as pd
    from app.analysis.patterns import detect_all_patterns

    empty_df = pd.DataFrame(columns=["transaction_id", "timestamp", "sender_account", "receiver_account", "amount_usd"])
    assert detect_all_patterns(empty_df) == []

    # Synthetic burst: 16 transfers from ACC_B in 10 minutes
    base = pd.Timestamp("2026-01-10T10:00:00Z")
    rows = [
        dict(
            transaction_id=f"TXB{i:03d}",
            timestamp=base + pd.Timedelta(seconds=i * 30),
            sender_account="ACC_B",
            receiver_account=f"ACC_R{i}",
            amount_usd=1500.0,
        )
        for i in range(16)
    ]
    pats = detect_all_patterns(pd.DataFrame(rows))
    assert any(p["pattern_type"] == "burst" and "ACC_B" in p["accounts"] for p in pats)
