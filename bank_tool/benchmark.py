"""One bank vs. its peers: the numbers behind section 3 of the app, shared with the demo builder."""
from __future__ import annotations

import pandas as pd

from bank_tool import peers as P
from bank_tool.metrics import METRICS


def fmt_pct(x, digits=1):
    return "n/a" if x is None or pd.isna(x) else f"{x:.{digits}f}%"


def benchmark(universe: pd.DataFrame, cert: int, band=None, geography: str = "auto") -> dict:
    peer_df, rule = P.select_peers(universe, cert, band=band, geography=geography)
    me = universe.loc[cert]
    summary = P.peer_summary(peer_df)
    ranks, rows, pct_by_key = {}, [], {}
    for key, (label, _explain, lower_better) in METRICS.items():
        val, med = me[key], summary.loc[key, "median"]
        rank = None if lower_better is None else P.percentile_rank(val, peer_df[key], lower_is_better=lower_better)
        pct_by_key[key] = rank
        if rank is not None:
            ranks[label] = rank
        rows.append({"Metric": label, "This bank": fmt_pct(val, 2), "Peer median": fmt_pct(med, 2),
                     "Percentile": "-" if rank is None else f"{rank:.0f}"})
    return {"peers": peer_df, "rule": rule, "summary": summary, "rows": rows, "ranks": ranks,
            "pct_by_key": pct_by_key}
