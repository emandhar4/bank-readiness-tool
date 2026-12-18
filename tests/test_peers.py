import pandas as pd
import pytest

from bank_tool import peers as p


def make_history():
    """Tiny 5-quarter, 4-bank dataset with hand-checkable answers."""
    dates = pd.to_datetime(["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30"])
    banks = {
        # cert: (state, region, assets, eeffq, ieffq, dep_start)
        1: ("GA", 5, 500_000, 60, 100, 400_000),
        2: ("GA", 5, 600_000, 50, 100, 500_000),
        3: ("FL", 5, 700_000, 70, 100, 600_000),
        4: ("GA", 5, 5_000_000, 40, 100, 4_000_000),  # different band
    }
    rows = []
    for cert, (st, rg, assets, e, i, dep) in banks.items():
        for k, d in enumerate(dates):
            rows.append(dict(CERT=cert, NAME=f"Bank {cert}", STALP=st, FDICDBS=rg, SPECGRP=8, CB=1,
                             date=d, ASSET=assets, EEFFQ=e, IEFFQ=i, DEP=dep * (1 + 0.1 * (k == 4)),
                             LNLSNET=dep * 0.8, ROAQ=1.0 + cert / 10, ROEQ=10.0, NIMYQ=3.5,
                             NONIXAYQ=2.5))
    return pd.DataFrame(rows)


def test_band_index_edges():
    assert p.band_index(99_999) == 0
    assert p.band_index(100_000) == 1
    assert p.band_index(999_999) == 2
    assert p.band_index(1_000_000) == 3
    assert p.band_index(None) is None


def test_universe_metrics_ttm_and_growth():
    u = p.universe_metrics(make_history())
    assert u.loc[1, "efficiency_ratio"] == pytest.approx(60.0)
    assert u.loc[1, "deposit_growth_yoy"] == pytest.approx(10.0)
    assert u.loc[1, "loan_to_deposit"] == pytest.approx(80 / 1.1, rel=1e-6)
    assert u.loc[4, "band"] == 4


def test_ttm_none_when_quarter_missing():
    h = make_history()
    h = h[~((h.CERT == 2) & (h.date == pd.Timestamp("2026-03-31")))]
    assert pd.isna(p.universe_metrics(h).loc[2, "efficiency_ratio"])


def test_select_peers_widens_from_state_to_region():
    u = p.universe_metrics(make_history())
    peers, rule = p.select_peers(u, 1, min_peers=2)
    # Only bank 2 is GA + same band, so it widens to the Atlanta region (banks 2 and 3).
    assert set(peers.index) == {2, 3}
    assert "Atlanta" in rule and "widened" in rule


def test_select_peers_excludes_self_and_other_bands():
    u = p.universe_metrics(make_history())
    peers, _ = p.select_peers(u, 1, geography="national")
    assert 1 not in peers.index and 4 not in peers.index


def test_select_peers_excludes_credit_card_banks():
    h = make_history()
    h.loc[h.CERT == 3, "SPECGRP"] = p.CREDIT_CARD_SPECGRP
    peers, _ = p.select_peers(p.universe_metrics(h), 1, geography="national")
    assert 3 not in peers.index


def test_tiny_peer_group_warns():
    u = p.universe_metrics(make_history())
    peers, rule = p.select_peers(u, 1, min_peers=50)
    assert "caution" in rule


def test_percentile_rank_direction():
    peers = [50, 60, 70, 80]
    assert p.percentile_rank(55, peers, lower_is_better=True) == 75.0   # beats 60, 70, 80
    assert p.percentile_rank(55, peers, lower_is_better=False) == 25.0  # beats only 50
    assert p.percentile_rank(60, peers, lower_is_better=True) == 62.5   # tie counts half
    assert p.percentile_rank(None, peers) is None
    assert p.percentile_rank(10, []) is None


def test_quartile_score():
    assert [p.quartile_score(x) for x in (0, 24.9, 25, 50, 74.9, 75, 100)] == [1, 1, 2, 3, 3, 4, 4]
    assert p.quartile_score(None) is None


def test_peer_summary_median():
    u = p.universe_metrics(make_history())
    s = p.peer_summary(u.loc[[1, 2, 3]])
    assert s.loc["efficiency_ratio", "median"] == pytest.approx(60.0)
