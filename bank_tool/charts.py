"""Plotly charts sized for a phone screen."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

TOP_INNOVATOR_LINE = 52.0  # from my internship research; ~top quartile in live FDIC data
BANK_COLOR = "#2563eb"
PEER_COLOR = "#9ca3af"
GOOD = "#16a34a"
BAD = "#dc2626"
MID = "#f59e0b"

_LAYOUT = dict(height=320, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.2),
               font=dict(size=13))


def efficiency_trend(bank_metrics: pd.DataFrame, peer_median: float | None) -> go.Figure:
    df = bank_metrics.dropna(subset=["efficiency_ratio"])
    fig = go.Figure()
    quarters = df["date"].dt.year.astype(str) + " Q" + df["date"].dt.quarter.astype(str)
    fig.add_trace(go.Scatter(x=quarters, y=df["efficiency_ratio"], mode="lines+markers",
                             name="This bank (quarterly)", line=dict(color=BANK_COLOR, width=3)))
    fig.add_hline(y=TOP_INNOVATOR_LINE, line_dash="dash", line_color=GOOD,
                  annotation_text="52% top-innovator line", annotation_position="bottom left")
    if peer_median is not None and not pd.isna(peer_median):
        fig.add_hline(y=peer_median, line_dash="dot", line_color=PEER_COLOR,
                      annotation_text=f"Peer median {peer_median:.1f}%", annotation_position="top left")
    fig.update_layout(title="Efficiency ratio over time (lower is better)", yaxis_title="%", **_LAYOUT)
    return fig


def readiness_radar(dims: dict) -> go.Figure:
    """Spider chart of the 6 dimension scores on the 1-4 scale."""
    names = [d["name"] for d in dims.values()]
    vals = [d["score"] if d["score"] is not None else 0 for d in dims.values()]
    fig = go.Figure(go.Scatterpolar(r=vals + vals[:1], theta=names + names[:1], fill="toself",
                                    line=dict(color=BANK_COLOR), name="This bank"))
    fig.update_layout(polar=dict(bgcolor="rgba(0,0,0,0)", radialaxis=dict(range=[0, 4], tickvals=[1, 2, 3, 4])),
                      title="Readiness by dimension (4 = Leading)", showlegend=False,
                      **{**_LAYOUT, "height": 380, "margin": dict(l=50, r=50, t=50, b=30)})
    return fig


def percentile_bars(ranks: dict[str, float | None]) -> go.Figure:
    """Horizontal bars: 0 = worst in peer group, 100 = best."""
    items = [(k, v) for k, v in ranks.items() if v is not None and not pd.isna(v)]
    labels = [k for k, _ in items]
    values = [v for _, v in items]
    colors = [GOOD if v >= 75 else MID if v >= 25 else BAD for v in values]
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker_color=colors,
                           text=[f"{v:.0f}" for v in values], textposition="outside"))
    fig.add_vline(x=50, line_dash="dot", line_color=PEER_COLOR)
    fig.update_layout(title="Percentile vs. peers (100 = best)", xaxis=dict(range=[0, 110]),
                      **{**_LAYOUT, "height": 60 + 40 * max(len(items), 1)})
    fig.update_yaxes(autorange="reversed")
    return fig
