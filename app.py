"""Community Bank Innovation Readiness Tool: Streamlit entry point."""
import pandas as pd
import streamlit as st

from bank_tool import charts, data_store, fdic
from bank_tool import peers as peers_mod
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


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_universe() -> tuple[pd.DataFrame, str]:
    history, note = data_store.load_history()
    return peers_mod.universe_metrics(history), note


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

    # ---- 2. Peer group ------------------------------------------------------
    st.header("2. Peer group")
    try:
        with st.spinner("Loading all-bank data for peer comparison..."):
            universe, source_note = cached_universe()
    except Exception:
        st.error("Peer data is unavailable right now (FDIC API down and no saved snapshot).")
        st.stop()
    cert = int(bank.CERT)
    if cert not in universe.index:
        st.warning("This bank isn't in the latest all-bank FDIC quarter, so peers can't be built.")
        st.stop()
    default_band = universe.loc[cert, "band"]
    with st.expander("Adjust peer group", expanded=False):
        band = st.selectbox("Asset-size band", range(len(peers_mod.BANDS)),
                            index=int(default_band) if not pd.isna(default_band) else 2,
                            format_func=lambda i: peers_mod.BANDS[i][0])
        geo = st.radio("Geography", ["auto", "state", "region", "national"], horizontal=True,
                       format_func={"auto": "Auto", "state": "Same state", "region": "FDIC region",
                                    "national": "Nationwide"}.get)
    peer_df, rule = peers_mod.select_peers(universe, cert, band=band, geography=geo)
    st.markdown(f"**{len(peer_df)} peers**: {rule}.")
    st.caption(f"Peers = banks of similar size nearby, the way bank consultants and regulators "
               f"compare performance. {source_note}.")
    if len(peer_df) < peers_mod.MIN_PEERS:
        st.warning("Small peer group: percentile ranks can swing a lot with one bank.")
    if int(band) == 5:
        st.info("This bank is larger than a typical community bank ($10B+).")

    # ---- 3. Benchmark ------------------------------------------------------
    st.header("3. How it stacks up")
    me = universe.loc[cert]
    summary = peers_mod.peer_summary(peer_df)
    ranks, rows = {}, []
    for key, (label, explain, lower_better) in METRICS.items():
        val = me[key]
        med = summary.loc[key, "median"]
        rank = None if lower_better is None else peers_mod.percentile_rank(
            val, peer_df[key], lower_is_better=lower_better)
        if rank is not None:
            ranks[label] = rank
        rows.append({"Metric": label, "This bank": fmt_pct(val, 2), "Peer median": fmt_pct(med, 2),
                     "Percentile": "-" if rank is None else f"{rank:.0f}"})
    st.plotly_chart(charts.efficiency_trend(bank_metrics(fin).tail(8), summary.loc["efficiency_ratio", "median"]),
                    use_container_width=True, config={"displayModeBar": False})
    st.caption("The blue line is this bank's quarterly efficiency ratio. The green dashed line is the "
               "52% mark that top-innovating community banks run below (my internship research; about "
               "the top quartile in live FDIC data). The gray line is the peer median.")
    st.plotly_chart(charts.percentile_bars(ranks), use_container_width=True, config={"displayModeBar": False})
    st.caption("Percentile = share of peers this bank beats. 75+ is top quartile (green), under 25 is "
               "bottom quartile (red). Loan-to-deposit has no 'better' direction, so it isn't ranked.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.session_state["benchmark"] = {"bank": bank.NAME, "cert": cert, "rule": rule, "n_peers": len(peer_df),
                                     "metrics": rows, "ranks": ranks, "as_of": as_of}
else:
    st.info("Type a bank name to start. Try **Colony** with state **GA**.")
