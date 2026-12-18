"""FDIC BankFind Suite API client.

Docs: https://api.fdic.gov/banks/docs/
All dollar amounts from the FDIC are in THOUSANDS of dollars.
Field names are verified against the FDIC's risview_properties.yaml (see RESEARCH.md).
"""
from __future__ import annotations

import os
import time
from datetime import date

import pandas as pd
import requests

BASE_URL = "https://api.fdic.gov/banks"
TIMEOUT = 30

# Quarterly ("...Q") fields are used for trends; YTD fields reset every Q1.
FINANCIAL_FIELDS = [
    "CERT", "NAME", "STALP", "REPDTE", "ASSET", "DEP", "LNLSNET",
    "EEFFQ", "IEFFQ", "EEFFQR",          # efficiency ratio parts + FDIC's own ratio
    "ROAQ", "ROEQ", "NIMYQ", "NONIXAYQ",  # FDIC quarterly ratios (need average balances)
    "NONIXQ", "LNLSDEPR", "NUMEMP",
    "CB", "FDICDBS", "SPECGRP", "BKCLASS",
]

INSTITUTION_FIELDS = [
    "CERT", "NAME", "CITY", "STALP", "ASSET", "REPDTE", "ESTYMD",
    "ACTIVE", "BKCLASS", "CB", "FDICDBS",
]


class FDICError(RuntimeError):
    """Raised when the FDIC API cannot be reached or returns an error."""


def _get(endpoint: str, params: dict, retries: int = 3) -> dict:
    params = dict(params)
    key = os.getenv("FDIC_API_KEY")
    if key:
        params["api_key"] = key
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.get(f"{BASE_URL}/{endpoint}", params=params, timeout=TIMEOUT)
            if resp.status_code == 429:  # rate limited: back off and retry
                time.sleep(2 ** attempt)
                continue
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as err:
            last_err = err
            time.sleep(2 ** attempt)
    raise FDICError(f"FDIC API request failed: {last_err}")


def _rows(payload: dict) -> list[dict]:
    return [item["data"] for item in payload.get("data", [])]


def search_banks(name: str, state: str | None = None, limit: int = 25) -> pd.DataFrame:
    """Search active FDIC-insured banks by name, optionally within a state."""
    name = name.strip()
    if not name:
        return pd.DataFrame(columns=INSTITUTION_FIELDS)
    filters = "ACTIVE:1"
    if state:
        filters += f" AND STALP:{state.upper()}"
    payload = _get("institutions", {
        "search": f"NAME:{name}",
        "filters": filters,
        "fields": ",".join(INSTITUTION_FIELDS),
        "sort_by": "ASSET",
        "sort_order": "DESC",
        "limit": limit,
    })
    return pd.DataFrame(_rows(payload), columns=INSTITUTION_FIELDS)


def get_bank_financials(cert: int, quarters: int = 8) -> pd.DataFrame:
    """Most recent `quarters` quarters for one bank (we fetch 4 extra for YoY growth)."""
    payload = _get("financials", {
        "filters": f"CERT:{int(cert)}",
        "fields": ",".join(FINANCIAL_FIELDS),
        "sort_by": "REPDTE",
        "sort_order": "DESC",
        "limit": quarters + 4,
    })
    return normalize_financials(_rows(payload))


def get_quarter_all_banks(repdte: str) -> pd.DataFrame:
    """Every bank's financials for one quarter end (YYYYMMDD). ~4,300 rows in one call."""
    payload = _get("financials", {
        "filters": f"REPDTE:{repdte}",
        "fields": ",".join(FINANCIAL_FIELDS),
        "limit": 10000,
    })
    return normalize_financials(_rows(payload))


def latest_quarter() -> str:
    """Report date (YYYYMMDD) of the newest quarter the API has."""
    payload = _get("financials", {
        "fields": "REPDTE", "sort_by": "REPDTE", "sort_order": "DESC", "limit": 1,
    })
    rows = _rows(payload)
    if not rows:
        raise FDICError("FDIC API returned no financial data")
    return str(rows[0]["REPDTE"])


def previous_quarters(repdte: str, n: int) -> list[str]:
    """List of n quarter-end dates ending at repdte, newest first. Pure function."""
    y, m = int(repdte[:4]), int(repdte[4:6])
    out = []
    for _ in range(n):
        last_day = {3: 31, 6: 30, 9: 30, 12: 31}[m]
        out.append(date(y, m, last_day).strftime("%Y%m%d"))
        m -= 3
        if m == 0:
            m, y = 12, y - 1
    return out


def normalize_financials(rows: list[dict]) -> pd.DataFrame:
    """Turn raw API rows into a typed DataFrame sorted oldest to newest."""
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=FINANCIAL_FIELDS + ["date"])
    for col in FINANCIAL_FIELDS:
        if col not in df.columns:
            df[col] = pd.NA
    df["REPDTE"] = df["REPDTE"].astype(str)
    df["date"] = pd.to_datetime(df["REPDTE"], format="%Y%m%d")
    numeric = [c for c in FINANCIAL_FIELDS if c not in ("NAME", "STALP", "REPDTE", "BKCLASS")]
    for col in numeric:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.sort_values("date").reset_index(drop=True)
