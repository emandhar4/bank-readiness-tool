"""Bank performance ratios.

Every ratio is a small pure function so it can be unit tested against real FDIC numbers.
Inputs are FDIC values (dollar fields in $ thousands). Outputs are percentages (61.57 = 61.57%).
A ratio that cannot be computed honestly (zero/negative denominator, missing data) returns None.
"""
from __future__ import annotations

import math

import pandas as pd

MERGER_JUMP_THRESHOLD = 0.15  # quarter-over-quarter asset growth above this suggests an acquisition

# Display metadata: label, one-line plain-English explanation, and whether lower is better.
METRICS = {
    "efficiency_ratio": ("Efficiency ratio", "Cents spent to earn each $1 of revenue. Lower is better.", True),
    "roa": ("Return on assets (ROA)", "Annualized profit as a % of everything the bank owns. Higher is better.", False),
    "roe": ("Return on equity (ROE)", "Annualized profit as a % of shareholders' money. Higher is better.", False),
    "nim": ("Net interest margin (NIM)", "Spread between what loans earn and what deposits cost. Higher is better.", False),
    "nonint_exp_to_assets": ("Noninterest expense / avg assets", "Operating cost (people, tech, branches) relative to size. Lower is leaner.", True),
    "loan_to_deposit": ("Loan-to-deposit ratio", "How much of its deposits the bank lends out. 70-90% is typical.", None),
    "deposit_growth_yoy": ("Deposit growth (YoY)", "Change in total deposits vs. the same quarter last year.", False),
}


def _valid(x) -> bool:
    return x is not None and not (isinstance(x, float) and math.isnan(x)) and not pd.isna(x)


def safe_ratio(numerator, denominator) -> float | None:
    """numerator / denominator * 100, or None if it can't be computed meaningfully."""
    if not (_valid(numerator) and _valid(denominator)) or denominator <= 0:
        return None
    return float(numerator) / float(denominator) * 100


def efficiency_ratio(noninterest_expense, revenue) -> float | None:
    """Noninterest expense / (net interest income + noninterest income).

    FDIC provides the numerator (EEFF*) and denominator (IEFF*) directly.
    Negative or zero revenue makes the ratio meaningless, so we return None.
    """
    return safe_ratio(noninterest_expense, revenue)


def loan_to_deposit(net_loans, deposits) -> float | None:
    return safe_ratio(net_loans, deposits)


def growth_rate(current, prior) -> float | None:
    """Percent change from prior to current."""
    if not (_valid(current) and _valid(prior)) or prior <= 0:
        return None
    return (float(current) / float(prior) - 1) * 100


def _shift_year(d: pd.Timestamp) -> pd.Timestamp:
    return (d - pd.DateOffset(years=1)) + pd.offsets.MonthEnd(0)


def ttm_efficiency_ratio(fin: pd.DataFrame, as_of: pd.Timestamp | None = None) -> float | None:
    """Trailing-twelve-month efficiency ratio: sum of last 4 quarterly expenses / revenues.

    Requires all 4 quarters ending at `as_of` (default: latest) to be present;
    otherwise returns None rather than mixing in a stale or missing quarter.
    """
    if fin.empty:
        return None
    as_of = as_of if as_of is not None else fin["date"].max()
    wanted = [as_of]
    for _ in range(3):
        prev = wanted[-1] - pd.offsets.QuarterEnd(1)
        wanted.append(prev)
    window = fin[fin["date"].isin(wanted)]
    if len(window) < 4 or window[["EEFFQ", "IEFFQ"]].isna().any().any():
        return None
    return efficiency_ratio(window["EEFFQ"].sum(), window["IEFFQ"].sum())


def missing_quarters(fin: pd.DataFrame) -> list[pd.Timestamp]:
    """Quarter ends between the first and last report that have no data."""
    if fin.empty:
        return []
    expected = pd.date_range(fin["date"].min(), fin["date"].max(), freq="QE")
    have = set(fin["date"])
    return [d for d in expected if d not in have]


def merger_flags(fin: pd.DataFrame, threshold: float = MERGER_JUMP_THRESHOLD) -> list[pd.Timestamp]:
    """Quarters where total assets jumped more than `threshold` vs. the prior quarter."""
    out = []
    f = fin.sort_values("date").reset_index(drop=True)
    for i in range(1, len(f)):
        g = growth_rate(f.loc[i, "ASSET"], f.loc[i - 1, "ASSET"])
        if g is not None and g / 100 > threshold:
            out.append(f.loc[i, "date"])
    return out


def bank_metrics(fin: pd.DataFrame) -> pd.DataFrame:
    """One row per quarter with every metric the app shows, oldest to newest."""
    f = fin.sort_values("date").reset_index(drop=True)
    by_date = dict(zip(f["date"], f["DEP"]))
    rows = []
    for _, r in f.iterrows():
        rows.append({
            "date": r["date"],
            "assets": r["ASSET"],
            "efficiency_ratio": efficiency_ratio(r["EEFFQ"], r["IEFFQ"]),
            "roa": r["ROAQ"] if _valid(r["ROAQ"]) else None,
            "roe": r["ROEQ"] if _valid(r["ROEQ"]) else None,
            "nim": r["NIMYQ"] if _valid(r["NIMYQ"]) else None,
            "nonint_exp_to_assets": r["NONIXAYQ"] if _valid(r["NONIXAYQ"]) else None,
            "loan_to_deposit": loan_to_deposit(r["LNLSNET"], r["DEP"]),
            "deposit_growth_yoy": growth_rate(r["DEP"], by_date.get(_shift_year(r["date"]))),
        })
    return pd.DataFrame(rows)


def latest_snapshot(fin: pd.DataFrame) -> dict:
    """Headline numbers for the newest quarter, with TTM efficiency as the headline."""
    m = bank_metrics(fin)
    if m.empty:
        return {}
    snap = m.iloc[-1].to_dict()
    snap["efficiency_ratio_quarter"] = snap["efficiency_ratio"]
    snap["efficiency_ratio"] = ttm_efficiency_ratio(fin)
    return snap
