"""Load all-bank history for peer benchmarking, from a saved snapshot or the live API.

Pulling 5 quarters for ~4,300 banks takes ~25 seconds live, so we keep a compressed
snapshot in data/. The app uses the snapshot instantly and refreshes it when FDIC
publishes a newer quarter. If the API is down, the snapshot still works (demo-safe).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from bank_tool import fdic

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
HISTORY_QUARTERS = 5  # 4 for trailing efficiency + 1 year-ago quarter for deposit growth


def snapshot_path(repdte: str) -> Path:
    return DATA_DIR / f"all_banks_{repdte}.csv.gz"


def latest_snapshot_file() -> Path | None:
    files = sorted(DATA_DIR.glob("all_banks_*.csv.gz"))
    return files[-1] if files else None


def read_snapshot(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"REPDTE": str, "NAME": str, "STALP": str, "BKCLASS": str})
    df["date"] = pd.to_datetime(df["REPDTE"], format="%Y%m%d")
    return df


def build_snapshot(repdte: str | None = None) -> Path:
    """Fetch HISTORY_QUARTERS quarters ending at repdte (default: newest) and save them."""
    repdte = repdte or fdic.latest_quarter()
    frames = [fdic.get_quarter_all_banks(q) for q in fdic.previous_quarters(repdte, HISTORY_QUARTERS)]
    hist = pd.concat(frames, ignore_index=True)
    DATA_DIR.mkdir(exist_ok=True)
    path = snapshot_path(repdte)
    hist.drop(columns=["date"]).to_csv(path, index=False, compression="gzip")
    return path


def load_history(prefer_live: bool = True) -> tuple[pd.DataFrame, str]:
    """Return (history, source note). Never raises if any snapshot exists."""
    snap = latest_snapshot_file()
    if prefer_live:
        try:
            newest = fdic.latest_quarter()
            if snap is None or snap.name != snapshot_path(newest).name:
                snap = build_snapshot(newest)
            return read_snapshot(snap), f"FDIC data through {newest[:4]}-{newest[4:6]}-{newest[6:]}"
        except fdic.FDICError:
            if snap is None:
                raise
            return read_snapshot(snap), "FDIC API unavailable, using saved snapshot"
    if snap is None:
        raise FileNotFoundError("No saved snapshot in data/")
    return read_snapshot(snap), "Saved snapshot (demo mode)"
