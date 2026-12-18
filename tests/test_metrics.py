"""Ratio tests. The fixture is a real FDIC API response for Colony Bank (CERT 22257),
saved Dec 18, 2026, so expected values can be checked against FDIC's own published ratios."""
import json
from pathlib import Path

import pandas as pd
import pytest

from bank_tool import metrics as m
from bank_tool.fdic import normalize_financials, previous_quarters

FIXTURE = Path(__file__).parent / "fixtures" / "colony_22257.json"


@pytest.fixture(scope="module")
def colony():
    rows = [item["data"] for item in json.loads(FIXTURE.read_text())["data"]]
    return normalize_financials(rows)


# ---- pure ratio functions -------------------------------------------------

def test_efficiency_ratio_basic():
    # Colony Q3 2026: EEFFQ 27,363 / IEFFQ 44,444
    assert m.efficiency_ratio(27363, 44444) == pytest.approx(61.567, abs=0.001)


@pytest.mark.parametrize("revenue", [0, -500, None, float("nan")])
def test_efficiency_ratio_invalid_revenue_returns_none(revenue):
    assert m.efficiency_ratio(1000, revenue) is None


def test_loan_to_deposit():
    assert m.loan_to_deposit(2_482_739, 2_991_607) == pytest.approx(82.990, abs=0.001)
    assert m.loan_to_deposit(100, 0) is None


def test_growth_rate():
    assert m.growth_rate(110, 100) == pytest.approx(10.0)
    assert m.growth_rate(90, 100) == pytest.approx(-10.0)
    assert m.growth_rate(100, 0) is None
    assert m.growth_rate(None, 100) is None


# ---- against FDIC's own published ratios ----------------------------------

def test_quarterly_efficiency_matches_fdic_for_every_quarter(colony):
    ours = m.bank_metrics(colony)["efficiency_ratio"]
    for mine, fdic in zip(ours, colony["EEFFQR"]):
        assert mine == pytest.approx(fdic, abs=0.01)  # FDIC rounds to 2 decimals


def test_loan_to_deposit_matches_fdic_for_every_quarter(colony):
    ours = m.bank_metrics(colony)["loan_to_deposit"]
    for mine, fdic in zip(ours, colony["LNLSDEPR"]):
        assert mine == pytest.approx(fdic, abs=0.001)


def test_fdic_ratios_passed_through_with_right_units(colony):
    latest = m.bank_metrics(colony).iloc[-1]
    assert latest["roa"] == pytest.approx(1.20)
    assert latest["nim"] == pytest.approx(3.73)
    assert latest["nonint_exp_to_assets"] == pytest.approx(3.06)
    assert latest["assets"] == 3_632_352  # $ thousands = $3.63B


# ---- TTM headline, growth, flags -------------------------------------------

def test_ttm_efficiency_hand_calculated(colony):
    # (27,363 + 26,241 + 27,359 + 25,523) / (44,444 + 43,073 + 40,819 + 37,827)
    expected = 106_486 / 166_163 * 100
    assert m.ttm_efficiency_ratio(colony) == pytest.approx(expected, abs=1e-6)
    assert round(expected, 1) == 64.1


def test_ttm_returns_none_when_a_quarter_is_missing(colony):
    gappy = colony[colony["date"] != pd.Timestamp("2026-03-31")]
    assert m.ttm_efficiency_ratio(gappy) is None
    assert pd.Timestamp("2026-03-31") in m.missing_quarters(gappy)


def test_deposit_growth_yoy(colony):
    latest = m.bank_metrics(colony).iloc[-1]
    assert latest["deposit_growth_yoy"] == pytest.approx((2_991_607 / 2_617_957 - 1) * 100, abs=1e-6)


def test_deposit_growth_none_without_prior_year(colony):
    first = m.bank_metrics(colony).iloc[0]
    assert first["deposit_growth_yoy"] is None or pd.isna(first["deposit_growth_yoy"])


def test_merger_flag_catches_q4_2025_jump(colony):
    # Assets went from $3.14B to $3.72B (+18.5%) in Q4 2025.
    assert pd.Timestamp("2025-12-31") in m.merger_flags(colony)


def test_no_missing_quarters_in_clean_history(colony):
    assert m.missing_quarters(colony) == []


def test_latest_snapshot_uses_ttm_headline(colony):
    snap = m.latest_snapshot(colony)
    assert snap["efficiency_ratio"] == pytest.approx(64.09, abs=0.01)
    assert snap["efficiency_ratio_quarter"] == pytest.approx(61.57, abs=0.01)


# ---- helpers / edge cases --------------------------------------------------

def test_previous_quarters_crosses_year_boundary():
    assert previous_quarters("20260331", 3) == ["20260331", "20251231", "20250930"]


def test_normalize_empty_rows():
    df = normalize_financials([])
    assert df.empty and "date" in df.columns
    assert m.bank_metrics(df).empty
    assert m.latest_snapshot(df) == {}
