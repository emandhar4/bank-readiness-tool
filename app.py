"""Community Bank Innovation Readiness Tool: Streamlit entry point."""
import pandas as pd
import streamlit as st

from bank_tool import fdic
from bank_tool.metrics import METRICS, latest_snapshot, merger_flags, missing_quarters, bank_metrics

st.set_page_config(page_title="Bank Innovation Readiness", page_icon="🏦", layout="centered")

STATES = ["", "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN",
          "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
          "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "PR", "RI", "SC", "SD", "TN", "TX", "UT", "VT",
          "VA", "WA", "WV", "WI", "WY"]


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_search(name: str, state: str) -> pd.DataFrame:
    return fdic.search_banks(name, state or None)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_financials(cert: int) -> pd.DataFrame:
    return fdic.get_bank_financials(cert)


def fmt_pct(x, digits=1):
    return "n/a" if x is None or pd.isna(x) else f"{x:.{digits}f}%"


def fmt_assets(thousands):
    if thousands is None or pd.isna(thousands):
        return "n/a"
    dollars = thousands * 1000
    return f"${dollars / 1e9:.2f}B" if dollars >= 1e9 else f"${dollars / 1e6:.0f}M"


st.title("🏦 Community Bank Innovation Readiness")
st.caption("Benchmark any US bank against its peers with live FDIC data. "
           "Inspired by my consulting internship work with community banks.")

# ---- 1. Pick a bank ---------------------------------------------------------
st.header("1. Pick a bank")
col1, col2 = st.columns([3, 1])
name = col1.text_input("Bank name", placeholder="e.g. Colony Bank")
state = col2.selectbox("State", STATES, index=0, help="Optional: narrows the search")

if name.strip():
    try:
        with st.spinner("Searching FDIC records..."):
            results = cached_search(name.strip(), state)
    except fdic.FDICError:
        st.error("Couldn't reach the FDIC API right now. Try again in a minute, or turn on demo mode.")
        st.stop()
    if results.empty:
        st.warning(f"No active FDIC-insured bank matches “{name}”"
                   f"{' in ' + state if state else ''}. Try fewer words (e.g. 'Colony' instead of "
                   "'Colony Bank of Georgia') or clear the state filter.")
        st.stop()
    labels = [f"{r.NAME} · {r.CITY}, {r.STALP} · {fmt_assets(r.ASSET)} · CERT {r.CERT}"
              for r in results.itertuples()]
    choice = st.selectbox(f"{len(results)} match(es)", range(len(labels)), format_func=lambda i: labels[i])
    bank = results.iloc[choice]

    try:
        with st.spinner("Pulling quarterly financials..."):
            fin = cached_financials(int(bank.CERT))
    except fdic.FDICError:
        st.error("Couldn't load this bank's financials from the FDIC right now.")
        st.stop()
    if fin.empty:
        st.warning("The FDIC has no financial reports for this bank yet.")
        st.stop()

    snap = latest_snapshot(fin)
    as_of = fin["date"].max().strftime("%b %d, %Y")
    st.subheader(f"{bank.NAME}")
    st.caption(f"{bank.CITY}, {bank.STALP} · Total assets {fmt_assets(snap['assets'])} · "
               f"Latest FDIC data: {as_of}")

    if len(fin) < 8:
        st.info(f"Only {len(fin)} quarter(s) of history (possibly a new bank), so trends are limited.")
    for gap in missing_quarters(fin):
        st.warning(f"No FDIC report for quarter ending {gap:%b %Y}.")
    for d in merger_flags(fin):
        st.info(f"Assets jumped more than 15% in the quarter ending {d:%b %Y}, likely an acquisition, "
                "so growth that quarter is not purely organic.")

    c = st.columns(2)
    keys = list(METRICS)
    for i, key in enumerate(keys):
        label, explain, _ = METRICS[key]
        if key == "efficiency_ratio":
            label += " (last 4 qtrs)"
        c[i % 2].metric(label, fmt_pct(snap.get(key), 2 if key in ("roa", "nim", "nonint_exp_to_assets") else 1),
                        help=explain)

    with st.expander("Quarterly detail (last 8 quarters)"):
        table = bank_metrics(fin).tail(8).copy()
        table["date"] = table["date"].dt.strftime("%Y-%m-%d")
        table["assets"] = table["assets"].map(fmt_assets)
        st.dataframe(table.rename(columns={k: v[0] for k, v in METRICS.items()}), hide_index=True)
else:
    st.info("Type a bank name to start. Try **Colony** with state **GA**.")
