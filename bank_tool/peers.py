"""Peer groups and percentile ranks.

Peer rule (see DECISIONS.md):
  1. Same asset band (UBPR-aligned).
  2. Same state; if fewer than MIN_PEERS, widen to the bank's FDIC region; then national.
  3. Exclude the bank itself, credit-card specialists, and banks with no valid efficiency ratio.
"""
from __future__ import annotations

import pandas as pd

from bank_tool.metrics import efficiency_ratio, growth_rate, loan_to_deposit

MIN_PEERS = 10
CREDIT_CARD_SPECGRP = 3  # FDIC asset concentration code for credit-card specialists

# (label, low, high) in $ thousands, aligned to FFIEC UBPR peer group breaks.
BANDS = [
    ("Under $100M", 0, 100_000),
    ("$100M-$300M", 100_000, 300_000),
    ("$300M-$1B", 300_000, 1_000_000),
    ("$1B-$3B", 1_000_000, 3_000_000),
    ("$3B-$10B", 3_000_000, 10_000_000),
    ("Over $10B", 10_000_000, float("inf")),
]

FDIC_REGIONS = {2: "New York", 5: "Atlanta", 9: "Chicago", 11: "Kansas City", 13: "Dallas", 14: "San Francisco"}

PEER_METRIC_COLUMNS = ["efficiency_ratio", "roa", "roe", "nim", "nonint_exp_to_assets",
                       "loan_to_deposit", "deposit_growth_yoy"]


def band_index(assets_thousands: float) -> int | None:
    if assets_thousands is None or pd.isna(assets_thousands):
        return None
    for i, (_, lo, hi) in enumerate(BANDS):
        if lo <= assets_thousands < hi:
            return i
    return None


def universe_metrics(history: pd.DataFrame) -> pd.DataFrame:
    """One row per bank for the latest quarter in `history` (all banks, several quarters).

    Efficiency is trailing-four-quarter; deposit growth compares to the same quarter a year earlier.
    """
    if history.empty:
        return pd.DataFrame()
    dates = sorted(history["date"].unique())
    latest = dates[-1]
    last4 = dates[-4:]
    year_ago = latest - pd.DateOffset(years=1) + pd.offsets.MonthEnd(0)

    cur = history[history["date"] == latest].set_index("CERT")
    window = history[history["date"].isin(last4)].groupby("CERT")
    sums = window[["EEFFQ", "IEFFQ"]].sum(min_count=1)
    counts = window["EEFFQ"].count()
    prior_dep = history[history["date"] == year_ago].set_index("CERT")["DEP"]

    out = pd.DataFrame(index=cur.index)
    out["name"] = cur["NAME"]
    out["state"] = cur["STALP"]
    out["region"] = cur["FDICDBS"]
    out["specgrp"] = cur["SPECGRP"]
    out["community_bank"] = cur["CB"]
    out["assets"] = cur["ASSET"]
    out["efficiency_ratio"] = [
        efficiency_ratio(sums.loc[c, "EEFFQ"], sums.loc[c, "IEFFQ"])
        if c in sums.index and counts.get(c, 0) == len(last4) == 4 else None
        for c in out.index
    ]
    out["roa"] = cur["ROAQ"]
    out["roe"] = cur["ROEQ"]
    out["nim"] = cur["NIMYQ"]
    out["nonint_exp_to_assets"] = cur["NONIXAYQ"]
    out["loan_to_deposit"] = [loan_to_deposit(l, d) for l, d in zip(cur["LNLSNET"], cur["DEP"])]
    out["deposit_growth_yoy"] = [growth_rate(cur.loc[c, "DEP"], prior_dep.get(c)) for c in out.index]
    out["band"] = out["assets"].map(band_index)
    out.attrs["as_of"] = latest
    return out


def select_peers(universe: pd.DataFrame, cert: int, band: int | None = None,
                 geography: str = "auto", min_peers: int = MIN_PEERS) -> tuple[pd.DataFrame, str]:
    """Return (peers, description of the rule used).

    geography: "auto" (state, then FDIC region, then national), "state", "region", or "national".
    """
    if cert not in universe.index:
        raise KeyError(f"CERT {cert} not in the FDIC data for this quarter")
    bank = universe.loc[cert]
    band = bank["band"] if band is None else band
    pool = universe[
        (universe.index != cert)
        & (universe["band"] == band)
        & (universe["specgrp"] != CREDIT_CARD_SPECGRP)
        & universe["efficiency_ratio"].notna()
    ]
    band_label = BANDS[int(band)][0] if band is not None and not pd.isna(band) else "unknown size"
    region_name = FDIC_REGIONS.get(int(bank["region"]), "its") if not pd.isna(bank["region"]) else "its"

    options = {
        "state": (pool[pool["state"] == bank["state"]], f"{band_label} banks in {bank['state']}"),
        "region": (pool[pool["region"] == bank["region"]], f"{band_label} banks in the FDIC {region_name} region"),
        "national": (pool, f"{band_label} banks nationwide"),
    }
    if geography != "auto":
        return options[geography]
    for key in ("state", "region", "national"):
        peers, desc = options[key]
        if len(peers) >= min_peers:
            if key != "state":
                desc += f" (widened: fewer than {min_peers} peers in {bank['state']})"
            return peers, desc
    peers, desc = options["national"]
    return peers, desc + f" (only {len(peers)} peers exist; treat ranks with caution)"


def percentile_rank(value, peer_values, lower_is_better: bool = False) -> float | None:
    """Percent of peers this bank does better than (ties count half). 100 = best in group."""
    vals = [v for v in peer_values if v is not None and not pd.isna(v)]
    if value is None or pd.isna(value) or not vals:
        return None
    if lower_is_better:
        better_than = sum(v > value for v in vals)
    else:
        better_than = sum(v < value for v in vals)
    ties = sum(v == value for v in vals)
    return (better_than + 0.5 * ties) / len(vals) * 100


def peer_summary(peers: pd.DataFrame) -> pd.DataFrame:
    """25th percentile, median and 75th percentile of each metric across peers."""
    return peers[PEER_METRIC_COLUMNS].apply(pd.to_numeric, errors="coerce").quantile([0.25, 0.5, 0.75]).T.rename(
        columns={0.25: "p25", 0.5: "median", 0.75: "p75"})


def quartile_score(percentile: float | None) -> int | None:
    """Map a percentile rank to the 1-4 maturity scale (bottom quartile = 1, top = 4)."""
    if percentile is None or pd.isna(percentile):
        return None
    return 1 if percentile < 25 else 2 if percentile < 50 else 3 if percentile < 75 else 4
