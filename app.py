"""Community Bank Innovation Readiness Tool: Streamlit entry point."""
import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from bank_tool import assessment, charts, data_store, fdic, memo, pdf_export
from bank_tool import peers as peers_mod
from bank_tool.metrics import METRICS, latest_snapshot, merger_flags, missing_quarters, bank_metrics

st.set_page_config(page_title="Bank Innovation Readiness", page_icon="🏦", layout="centered")
load_dotenv()


def gemini_key() -> str | None:
    try:
        return st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
    except Exception:  # no secrets.toml
        return os.getenv("GEMINI_API_KEY")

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
    ranks, rows, pct_by_key = {}, [], {}
    for key, (label, explain, lower_better) in METRICS.items():
        val = me[key]
        med = summary.loc[key, "median"]
        rank = None if lower_better is None else peers_mod.percentile_rank(
            val, peer_df[key], lower_is_better=lower_better)
        pct_by_key[key] = rank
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
    bench = {"bank": bank.NAME, "cert": cert, "rule": rule, "n_peers": len(peer_df),
             "metrics": rows, "ranks": ranks, "as_of": as_of}

    # ---- 4. Self-assessment -----------------------------------------------
    st.header("4. Innovation readiness self-assessment")
    st.caption("18 quick questions in 6 areas. Pick the answer closest to what the bank does today. "
               "Two questions are scored automatically from the FDIC numbers above.")
    auto = assessment.auto_answers(pct_by_key)
    answers: dict[str, int | None] = dict(auto)
    for dim_key, (dim_name, questions) in assessment.DIMENSIONS.items():
        with st.expander(dim_name, expanded=False):
            for q in questions:
                if q.auto_metric:
                    val = auto[q.id]
                    pct = pct_by_key.get(q.auto_metric)
                    st.markdown(f"**{q.text}:** "
                                + ("n/a (not enough data)" if val is None else
                                   f"{assessment.LEVELS[val]} ({val}/4), percentile {pct:.0f}"))
                    continue
                choice = st.radio(q.text, [1, 2, 3, 4], index=None, key=f"q_{cert}_{q.id}",
                                  format_func=lambda i, q=q: q.answers[i - 1])
                answers[q.id] = choice
    result = assessment.score(answers)
    n_answered = sum(1 for q in assessment.all_questions() if q.answers and answers.get(q.id))
    st.progress(n_answered / 16, text=f"{n_answered} of 16 questions answered")
    if result["index"] is not None:
        c1, c2 = st.columns(2)
        c1.metric("Readiness index", f"{result['index']:.0f} / 100", help="(average dimension score - 1) / 3 x 100")
        c2.metric("Overall level", result["level"])
        st.plotly_chart(charts.readiness_radar(result["dimensions"]), use_container_width=True,
                        config={"displayModeBar": False})
        st.caption("Each spoke is one area, scored 1 (Getting Started) to 4 (Leading). "
                   "A lopsided shape shows where the bank is strong and where it is held back.")
    gap_list = assessment.gaps(result)
    say_do = assessment.say_do_gap(answers)
    if say_do is not None and say_do >= 1.5:
        st.warning("The bank reports measured payoff from technology, but its FDIC efficiency and ROA rank "
                   "weak vs. peers. That gap is worth a conversation.")

    # ---- 5. Memo ------------------------------------------------------------
    st.header("5. Executive memo")
    st.caption("Do not enter confidential information: free-tier AI prompts may be used by the provider.")
    if n_answered < 16:
        st.info("Answer all 16 questions above to generate the memo.")
    else:
        memo_key = f"memo_{cert}_{hash(tuple(sorted((k, v) for k, v in answers.items() if v)))}"
        if st.button("Generate memo", type="primary"):
            ctx = memo.build_context(bench, result, gap_list, say_do)
            with st.spinner("Writing the memo..."):
                st.session_state[memo_key] = memo.make_memo(ctx, gemini_key())
        if memo_key in st.session_state:
            text, note = st.session_state[memo_key]
            st.caption(f"⚠️ {memo.DISCLAIMER}")
            st.caption(note)
            with st.container(border=True):
                st.markdown(text)
            st.download_button("Download PDF", pdf_export.memo_pdf(bank.NAME, text, memo.DISCLAIMER, note),
                               file_name=f"readiness_memo_{cert}.pdf", mime="application/pdf")
else:
    st.info("Type a bank name to start. Try **Colony** with state **GA**.")
