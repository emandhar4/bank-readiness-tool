# 🏦 Community Bank Innovation Readiness Tool

Benchmark any US bank against its peers using live FDIC data, score its readiness to innovate, and get a one-page executive memo, in about two minutes.

**Live app:** [community-bank-readiness.streamlit.app](https://community-bank-readiness.streamlit.app/) · Built by Mandhar Eppakayala (UGA Terry, MIS)

*Inspired by my consulting internship work with community banks.*

![Search and headline metrics](docs/screenshots/1-search-metrics.jpg)

## What it does

1. **Find a bank.** Search the FDIC's list of every active insured bank (about 4,300) by name and state.
2. **Build a fair peer group automatically.** Same asset-size band (the regulators' UBPR size breaks) and same state. If there are fewer than 10 peers, it widens to the FDIC region, then nationwide, and says so on screen.
3. **Benchmark 7 metrics over 8 quarters:** efficiency ratio (the headline), ROA, ROE, net interest margin, noninterest expense / assets, loan-to-deposit, and deposit growth. Each gets a percentile rank against peers.
4. **Score innovation readiness.** 18 questions in 6 areas on a 4-level scale, shown as a radar chart. Two questions are scored automatically from the bank's FDIC numbers, so one area rests on hard data, not opinion.
5. **Write the memo.** Gemini drafts a CEO-ready memo: an executive summary, standing vs. peers, the top 3 gaps, and a 90-day plan. Download it as a PDF.

![Peer benchmark](docs/screenshots/2-peer-benchmark.jpg)

| Readiness score | AI memo |
|---|---|
| ![Readiness radar](docs/screenshots/3-readiness-radar.jpg) | ![Executive memo](docs/screenshots/4-memo.jpg) |

## Why the efficiency ratio leads

The efficiency ratio is cents of expense per dollar of revenue (lower is better). My internship research found that top-innovating community banks run under 52%, against an industry average of about 60–62%. I checked that against live FDIC data (Q3 2026): the community-bank median is 62.4%, and under 52% is roughly the top quartile for $500M–$10B banks. A high ratio can also mean a bank is mid-investment in technology, so the memo is told not to treat it as simply "bad."

## Can you trust the numbers?

- **Spot-checked against the FDIC website:** 14 of 14 figures for two Georgia banks match the FDIC's own published ratios to two decimals ([docs/spot-check.md](docs/spot-check.md)).
- **46 automated tests**, including every ratio checked against the FDIC's published figures for a real bank across 12 quarters.
- **The AI can't make up numbers.** The tool calculates every figure itself and gives the AI only those facts. If the memo contains any number that isn't in the data, the tool throws it away and uses a rules-based memo built from the same facts.
- **Edge cases handled:** no search match, missing quarters, banks under 2 years old, likely acquisitions (asset jumps over 15% in a quarter), tiny peer groups, credit-card banks (excluded from peers), and FDIC or Gemini outages.

## Built to demo

- **Demo mode** runs fully offline with 3 Georgia banks: Classic City Bank (Athens, 95th percentile efficiency), Oconee State Bank (7th percentile), and Colony Bank (peer group widens to the FDIC Atlanta region). Demo self-assessment answers are illustrative samples, not answers from those banks.
- **Fast:** all-bank peer data is cached as a 1.3 MB snapshot that loads in 0.02 seconds (vs. ~25 seconds live) and refreshes itself when the FDIC publishes a new quarter.
- **Fails safely:** if Gemini's main model is overloaded, it switches to a backup model within seconds, then to the rules-based memo.

## Tech stack

Python · Streamlit · pandas · Plotly · FDIC BankFind Suite API · Google Gemini (`google-genai`) · fpdf2 · pytest. Hosted on Streamlit Community Cloud.

```
app.py                  Streamlit UI (5 sections)
bank_tool/fdic.py       FDIC API client (retries, rate limits)
bank_tool/metrics.py    Ratio math, trailing-4-quarter efficiency, edge-case flags
bank_tool/peers.py      Peer selection, percentile ranks
bank_tool/assessment.py Question bank and scoring
bank_tool/memo.py       Gemini prompt, fallbacks, number check
bank_tool/pdf_export.py PDF memo
scripts/build_demo.py   Rebuilds demo data
```

Design choices and trade-offs are explained in plain English in [DECISIONS.md](DECISIONS.md).

## Run it locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # add a free Gemini key from aistudio.google.com (optional)
streamlit run app.py
pytest                      # run the tests
```

Without a Gemini key, everything works and the memo uses the rules-based version.

## Data and disclaimers

- Financial data: [FDIC BankFind Suite API](https://api.fdic.gov/banks/docs/), from public Call Reports. Peer size bands follow the FFIEC Uniform Bank Performance Report (UBPR).
- The readiness questions and scoring are my own original framework, built on standard public ideas (a logic model and a generic 4-level maturity scale).
- Memos are AI-generated drafts for discussion only and are **not financial, investment, or regulatory advice**. Don't enter confidential information: free-tier AI prompts may be used by the provider.
