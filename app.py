"""Community Bank Innovation Readiness Tool: Streamlit entry point."""
import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from bank_tool import assessment, charts, data_store, fdic, memo, pdf_export
from bank_tool import peers as peers_mod
from bank_tool.benchmark import benchmark, fmt_pct
from bank_tool.metrics import METRICS, bank_metrics, latest_snapshot, merger_flags, missing_quarters

st.set_page_config(page_title="Bank Innovation Readiness", page_icon="🏦", layout="centered")
load_dotenv()

DEMO_FILE = Path(__file__).parent / "data" / "demo" / "demo_banks.json"
STATES = ["", "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN",
          "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
          "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "PR", "RI", "SC", "SD", "TN", "TX", "UT", "VT",
          "VA", "WA", "WV", "WI", "WY"]


def gemini_key() -> str | None:
    try:
        return st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
    except Exception:  # no secrets.toml
        return os.getenv("GEMINI_API_KEY")


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_search(name: str, state: str) -> pd.DataFrame:
    return fdic.search_banks(name, state or None)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_financials(cert: int) -> pd.DataFrame:
    return fdic.get_bank_financials(cert)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def cached_universe(prefer_live: bool) -> tuple[pd.DataFrame, str]:
    history, note = data_store.load_history(prefer_live=prefer_live)
    return peers_mod.universe_metrics(history), note


@st.cache_data(show_spinner=False)
def demo_banks() -> list[dict]:
    return json.loads(DEMO_FILE.read_text())["banks"] if DEMO_FILE.exists() else []


def fmt_assets(thousands):
    if thousands is None or pd.isna(thousands):
        return "n/a"
    dollars = thousands * 1000
    return f"${dollars / 1e9:.2f}B" if dollars >= 1e9 else f"${dollars / 1e6:.0f}M"


def chart(fig):
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


# ---- Header -------------------------------------------------------------------
st.title("🏦 Community Bank Innovation Readiness")
st.caption("Benchmark any US bank against its peers with live FDIC data, then score its readiness to "
           "innovate. Inspired by my consulting internship work with community banks.")
demo_mode = st.toggle("Demo mode (3 saved banks, works offline)", value=False,
                      help="Uses saved FDIC data and sample self-assessment answers, so it runs without internet.")

# ---- 1. Pick a bank -------------------------------------------------------------
st.header("1. Pick a bank")
demo = None
if demo_mode:
    banks = demo_banks()
    if not banks:
        st.error("Demo data is missing (data/demo/demo_banks.json).")
        st.stop()
    i = st.selectbox("Demo bank", range(len(banks)),
                     format_func=lambda i: f"{banks[i]['institution']['NAME']} · {banks[i]['institution']['CITY']}, "
                                           f"{banks[i]['institution']['STALP']}")
    demo = banks[i]
    bank = pd.Series(demo["institution"])
    fin = fdic.normalize_financials(demo["financials"])
    st.caption(f"📌 {demo['story']}")
else:
    col1, col2 = st.columns([3, 1])
    name = col1.text_input("Bank name", placeholder="e.g. Colony Bank")
    state = col2.selectbox("State", STATES, index=0, help="Optional: narrows the search")
    if not name.strip():
        st.info("Type a bank name to start (try **Colony** with state **GA**), or switch on demo mode above.")
        st.stop()
    try:
        with st.spinner("Searching FDIC records..."):
            results = cached_search(name.strip(), state)
    except fdic.FDICError:
        st.error("Couldn't reach the FDIC API right now. Try again in a minute, or switch on demo mode.")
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

cert = int(bank.CERT)
snap = latest_snapshot(fin)
as_of = fin["date"].max().strftime("%b %d, %Y")
st.subheader(bank.NAME)
st.caption(f"{bank.CITY}, {bank.STALP} · Total assets {fmt_assets(snap['assets'])} · Latest FDIC data: {as_of}")

if len(fin) < 8:
    st.info(f"Only {len(fin)} quarter(s) of history (possibly a new bank), so trends are limited.")
for gap in missing_quarters(fin):
    st.warning(f"No FDIC report for quarter ending {gap:%b %Y}.")
for d in merger_flags(fin):
    st.info(f"Assets jumped more than 15% in the quarter ending {d:%b %Y}, likely an acquisition, "
            "so growth that quarter is not purely organic.")

cols = st.columns(2)
for i, key in enumerate(METRICS):
    label, explain, _ = METRICS[key]
    if key == "efficiency_ratio":
        label += " (last 4 qtrs)"
    cols[i % 2].metric(label, fmt_pct(snap.get(key), 2 if key in ("roa", "nim", "nonint_exp_to_assets") else 1),
                       help=explain)

with st.expander("Quarterly detail (last 8 quarters)"):
    table = bank_metrics(fin).tail(8).copy()
    table["date"] = table["date"].dt.strftime("%Y-%m-%d")
    table["assets"] = table["assets"].map(fmt_assets)
    st.dataframe(table.rename(columns={k: v[0] for k, v in METRICS.items()}), hide_index=True)

# ---- 2. Peer group --------------------------------------------------------------
st.header("2. Peer group")
try:
    with st.spinner("Loading all-bank data for peer comparison..."):
        universe, source_note = cached_universe(prefer_live=not demo_mode)
except Exception:
    st.error("Peer data is unavailable right now (FDIC API down and no saved snapshot).")
    st.stop()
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
b = benchmark(universe, cert, band=band, geography=geo)
st.markdown(f"**{len(b['peers'])} peers**: {b['rule']}.")
st.caption("Peers = banks of similar size nearby, the way bank consultants and regulators compare "
           f"performance. {source_note}.")
if len(b["peers"]) < peers_mod.MIN_PEERS:
    st.warning("Small peer group: percentile ranks can swing a lot with one bank.")
if int(band) == 5:
    st.info("This bank is larger than a typical community bank ($10B+).")

# ---- 3. Benchmark --------------------------------------------------------------
st.header("3. How it stacks up")
chart(charts.efficiency_trend(bank_metrics(fin).tail(8), b["summary"].loc["efficiency_ratio", "median"]))
st.caption("The solid line is this bank's quarterly efficiency ratio (cents spent to earn each dollar of "
           "revenue). The green dashed line is the 52% mark that top-innovating community banks run below "
           "(my internship research; about the top quartile in live FDIC data). The gray line is the peer median.")
chart(charts.percentile_bars(b["ranks"]))
st.caption("Percentile = share of peers this bank beats. 75+ is top quartile (green), under 25 is "
           "bottom quartile (red). Loan-to-deposit has no 'better' direction, so it isn't ranked.")
st.dataframe(pd.DataFrame(b["rows"]), hide_index=True, use_container_width=True)
bench = {"bank": bank.NAME, "cert": cert, "rule": b["rule"], "n_peers": len(b["peers"]),
         "metrics": b["rows"], "as_of": as_of}

# ---- 4. Self-assessment -------------------------------------------------------
st.header("4. Innovation readiness self-assessment")
st.caption("16 quick questions in 6 areas. Pick the answer closest to what the bank does today. "
           "Two more are scored automatically from the FDIC numbers above.")
if demo:
    st.info("Demo answers are illustrative samples, not answers provided by this bank. Change any of them.")
    for qid, v in demo["sample_answers"].items():
        st.session_state.setdefault(f"q_{cert}_{qid}", v)
auto = assessment.auto_answers(b["pct_by_key"])
answers: dict[str, int | None] = dict(auto)
for dim_name, questions in assessment.DIMENSIONS.values():
    with st.expander(dim_name, expanded=False):
        for q in questions:
            if q.auto_metric:
                val, pct = auto[q.id], b["pct_by_key"].get(q.auto_metric)
                st.markdown(f"**{q.text}:** " + ("n/a (not enough data)" if val is None else
                                                 f"{assessment.LEVELS[val]} ({val}/4), percentile {pct:.0f}"))
                continue
            answers[q.id] = st.radio(q.text, [1, 2, 3, 4], index=None, key=f"q_{cert}_{q.id}",
                                     format_func=lambda i, q=q: q.answers[i - 1])
result = assessment.score(answers)
n_manual = sum(1 for q in assessment.all_questions() if q.answers)
n_answered = sum(1 for q in assessment.all_questions() if q.answers and answers.get(q.id))
st.progress(n_answered / n_manual, text=f"{n_answered} of {n_manual} questions answered")
if result["index"] is not None:
    c1, c2 = st.columns(2)
    c1.metric("Readiness index", f"{result['index']:.0f} / 100", help="(average area score - 1) / 3 x 100")
    c2.metric("Overall level", result["level"])
    chart(charts.readiness_radar(result["dimensions"]))
    st.caption("Each spoke is one area, scored 1 (Getting Started) to 4 (Leading). "
               "A lopsided shape shows where the bank is strong and where it is held back.")
gap_list = assessment.gaps(result)
say_do = assessment.say_do_gap(answers)
if say_do is not None and say_do >= 1.5:
    st.warning("The bank reports measured payoff from technology, but its FDIC efficiency and ROA rank "
               "weak vs. peers. That gap is worth a conversation.")

# ---- 5. Memo ------------------------------------------------------------------
st.header("5. Executive memo")
st.caption("Do not enter confidential information: free-tier AI prompts may be used by the provider.")
if n_answered < n_manual:
    st.info(f"Answer all {n_manual} questions above to generate the memo.")
    st.stop()
answer_sig = tuple(sorted((k, v) for k, v in answers.items() if v))
memo_key = f"memo_{cert}_{hash(answer_sig)}"
if demo and memo_key not in st.session_state and answers == {**demo["sample_answers"], **auto}:
    st.session_state[memo_key] = (demo["memo"], demo["memo_note"])
if st.button("Generate memo" if memo_key not in st.session_state else "Regenerate memo", type="primary"):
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
