# Phase 0 Research: Community Bank Innovation Readiness Tool

Researched December 18, 2026. Every number marked **(live)** came from the FDIC BankFind Suite API on that date. Latest data available: **Q3 2026 (report date 9/30/2026)**.

---

## Summary (read this first)

1. **The FDIC API is a great fit.** It's free, and one call returns every US bank (4,284) for a quarter in about 3 seconds. So we pull 8 quarters once, cache them, and compute all peer math locally. No key is required today. A Data.gov key rollout began in July 2026, so we'll support an optional key.
2. **Your internship numbers hold up against real data.** Median efficiency ratio for FDIC-defined community banks: **62.4%** (live, Q3 2026 YTD). "Under 52%" works out to roughly **the top quartile** of $500M–$10B banks. The industry-wide aggregate is lower (55.4%) because a few giant banks pull it down. That nuance is worth knowing for interviews.
3. **Peer groups:** use UBPR-style asset bands plus the same state. If that gives fewer than 10 peers, widen to the bank's FDIC region, then to national. Same-state peers alone leave 17% of banks with fewer than 10 peers; adding the FDIC-region fallback brings that to 0%.
4. **AI model:** `gemini-4-hydrogen` (free tier, stable, used in Google's own quickstart). Fallback: `gemini-3.5-flash-lite`. Last resort: a saved demo memo.
5. **Hosting:** Streamlit Community Cloud is still free. Watch out: apps sleep after **12 hours** without traffic, so open the link the morning of Feb 3.
6. **Timing risk:** Q4 2026 call reports are due about 30 days after quarter end, so new FDIC data may land in early February, right around the event. Demo mode will freeze a known-good snapshot.

---

## 1. Internship background (public-safe version)

My private internship notes are kept out of this repository because they are confidential.

What this public repo can say:
- The tool is *inspired by my consulting internship work with community banks*.
- From my internship research: top innovators run efficiency ratios under 52% vs. a 60–62% average. Section 2 independently checks this with live FDIC data.
- The broad ideas (efficiency ratio as a headline KPI, technology spend as investment, fintech partnerships, "high-touch and high-tech") also appear in public sources (section 4), and the tool cites those public sources.

---

## 2. FDIC BankFind Suite API

**Docs:** https://api.fdic.gov/banks/docs/ · **Spec:** https://api.fdic.gov/banks/docs/swagger.yaml · **Field definitions:** `risview_properties.yaml` (2,378 financial fields) and `institution_properties.yaml`, both in the same folder.

### Endpoints we need
| Endpoint | Use |
|---|---|
| `GET /banks/institutions` | Bank search by name (`search=NAME:Colony`) plus state filter (`filters=STALP:GA AND ACTIVE:1`). Returns CERT, name, city, state, assets, established date. |
| `GET /banks/financials` | Quarterly call report data. Filter by `CERT:22257` for one bank's history, or `REPDTE:20260930` for every bank in a quarter. |

Query syntax: `filters` uses `FIELD:value`, ranges `ASSET:[1000000 TO 10000000]`, `AND`/`OR`; field names must be UPPERCASE; `limit` up to 10,000; `sort_by`, `sort_order`, `offset` for paging.

### Exact field names for our metrics (verified in the field definitions)
| Metric | Field(s) | Notes |
|---|---|---|
| Efficiency ratio | `EEFFQ` ÷ `IEFFQ` (quarterly expense ÷ quarterly revenue); FDIC's own ratio is `EEFFQR` | `EEFFR`, `EEFF`, `IEFF` are **year-to-date** and reset every Q1 |
| Return on assets | `ROAQ` (quarterly, annualized); `ROA` is YTD | needs average assets, so we use FDIC's ratio |
| Return on equity | `ROEQ`; `ROE` is YTD | |
| Net interest margin | `NIMYQ`; `NIMY` is YTD | |
| Noninterest expense / avg assets | `NONIXAYQ`; `NONIXAY` is YTD | |
| Noninterest expense ($) | `NONIXQ` (quarterly), `NONIX` (YTD) | |
| Total assets | `ASSET` | **all dollar fields are in $ thousands** |
| Net loans | `LNLSNET` | |
| Deposits | `DEP` | |
| Loan-to-deposit ratio | `LNLSNET` ÷ `DEP`; FDIC's own ratio is `LNLSDEPR` | |
| Deposit growth YoY | `DEP`(t) ÷ `DEP`(t−4) − 1 | we compute it |
| Employees | `NUMEMP` | revenue per FTE possible later |
| Identity / filters | `CERT`, `NAME`, `STALP`, `REPDTE`, `CB` (FDIC community bank flag), `FDICDBS` (FDIC region), `BKCLASS`, `SPECGRP` (asset concentration) | |

### Real output for one bank (live): Colony Bank, Fitzgerald GA, CERT 22257
| Quarter | Assets ($K) | Deposits ($K) | Eff. ratio (qtr) | ROA (qtr) | NIM (qtr) | Loans/Deposits |
|---|---|---|---|---|---|---|
| 2026-09-30 | 3,632,352 | 2,991,607 | 61.57% | 1.20% | 3.73% | 82.99% |
| 2026-06-30 | 3,613,411 | 3,008,848 | 60.92% | 1.23% | 3.63% | 81.99% |
| 2026-03-31 | 3,705,164 | 3,074,075 | 67.03% | 0.94% | 3.50% | 78.34% |
| 2025-12-31 | 3,720,806 | 3,098,170 | 67.47% | 0.95% | 3.37% | 78.67% |
| 2025-09-30 | 3,139,991 | 2,617,957 | 71.11% | 0.77% | 3.26% | 77.86% |
| 2025-06-30 | 3,102,490 | 2,591,361 | 65.39% | 1.11% | 3.21% | 77.05% |
| 2025-03-31 | 3,160,265 | 2,648,929 | 65.17% | 0.91% | 3.01% | 72.71% |
| 2024-12-31 | 3,098,615 | 2,597,225 | 65.67% | 0.99% | 3.00% | 71.76% |

**Our calculation checks out:** Q3 2026 `EEFFQ` 27,363 ÷ `IEFFQ` 44,444 = **61.57%**, exactly what FDIC reports. Loans/deposits: 2,482,739 ÷ 2,991,607 = **82.99%**, matching `LNLSDEPR`. These become unit test fixtures.

### Quirks found (each one becomes an edge case or a test)
- **YTD vs. quarterly:** many fields come in both forms. Mixing them silently produces wrong trends. We use the `...Q` fields for trends.
- **Dates differ:** `/financials` returns `REPDTE` as `20260930`, while `/institutions` returns `09/30/2026`.
- **Acquisitions distort growth:** Colony's assets jumped 18% in Q4 2025, most likely an acquisition (to confirm). Year-over-year deposit growth of +14% is mostly M&A, not organic. We'll flag quarter-over-quarter asset jumps above 15%.
- **`CB` flag surprises:** Colony ($3.6B) is flagged `CB=0` (not a community bank) under the FDIC's research definition, which works at the holding-company level with an indexed size threshold and other tests. We'll show the flag but not filter on it by default.
- **Bad values:** 46 of 4,284 banks have a missing, negative, or above-200% efficiency ratio (usually negative or tiny revenue). Excluded from peer statistics and shown as "n/a".
- **Rate limit:** the response header says `x-ratelimit-limit: 20`. The window isn't documented, so we cache aggressively. Our design needs only about 9 calls per cold start.
- **Update frequency:** quarterly. Banks file call reports about 30 days after quarter end (35 days for some), and data appears in the API afterward. The `/institutions` index showed a same-day rebuild timestamp, so structure data refreshes often.
- **API key:** the docs say no key is currently required. Release 62.0 (07/21/2026) started a Data.gov API key rollout, so we'll support an optional `FDIC_API_KEY` secret in case one becomes required.

### Testing your 52% / 60–62% figures against live data (Q3 2026, YTD efficiency ratio)
| Asset band | Banks | 25th pct | Median | 75th pct | Share under 52% | Median ROA | Median NIM |
|---|---|---|---|---|---|---|---|
| Under $100M | 569 | 58.7% | 70.7% | 84.6% | 13% | 1.0% | 3.9% |
| $100M–$500M | 1,899 | 54.0% | 62.5% | 72.7% | 21% | 1.3% | 4.0% |
| $500M–$1B | 750 | 52.5% | 60.5% | 70.1% | 23% | 1.3% | 3.9% |
| $1B–$10B | 903 | 50.2% | 58.6% | 67.2% | 29% | 1.3% | 3.8% |
| Over $10B | 163 | 46.9% | 54.3% | 59.9% | 37% | 1.2% | 3.6% |

- All 3,783 FDIC-flagged community banks: **median 62.4%**, aggregate 61.0%.
- All banks, aggregate (sum of expenses ÷ sum of revenue): **55.4%**. A typical bank and "the industry" are different numbers. Your 60–62% matches the typical community bank.
- Corroboration: BankingLENS reports the middle half of $300M–$1B banks at 52.96%–70.35% in Q2 2026 ([source](https://bankinglens.com/learn/ffiec-peer-group-codes-explained)).

---

## 3. How banks are benchmarked in practice

**FFIEC UBPR** (the regulator-standard report) assigns each bank to a **national** peer group by charter and average assets ([codes explained](https://bankinglens.com/learn/ffiec-peer-group-codes-explained)):

| UBPR group | Insured commercial banks with assets of | Banks (Q2 2026) |
|---|---|---|
| 3 | $3B–$10B | 227 |
| 4 | $1B–$3B | 529 |
| 5 | $300M–$1B | 1,273 |
| 6 | $100M–$300M | 1,080 |
| 7 | $50M–$100M | 320 |
| 8 | under $50M | 133 |

Savings banks (101–104), credit card banks (201–203), bankers' banks (301), trust companies (401) and de novo banks (grouped by opening year) get their own groups, because their ratios aren't comparable.

**What consultants add:** UBPR groups are a starting point, not an end point ([OptimaFI](https://optimafi.com/news/why-your-banks-peer-group-is-a-strategy-decision/)). Custom peer sets narrow by geography (same market or state), business model (lending concentration), and size. Boards should know *why* each peer is in the set.

**FDIC community bank definition** ([FDIC](https://www.fdic.gov/community-banking-research-program/summary-fdic-research-definition-community-banking-0)): set at the organization level. It excludes banks with no loans or core deposits and specialty banks. Above an indexed size threshold (~$2.17B in 2024), a bank must also have loans/assets > 33%, core deposits/assets > 50%, a limited office count, offices in ≤ 3 states and ≤ 2 large metro areas.

**What "good" looks like for a community bank** (live medians above, plus common practitioner ranges):
- Efficiency ratio: ~62% typical; **≤ ~52% is top quartile**. Lower is better.
- ROA: ~1.0–1.3% typical; above 1% is generally considered solid.
- ROE: roughly 9–12% typical (depends heavily on capital levels).
- NIM: ~3.8–4.0% typical.
- Noninterest expense / avg assets: lower is leaner, but a rise can mean investment (see section 4).
- Loan-to-deposit: commonly 70–90%. Too low means idle funding; too high means liquidity pressure.

**How peer size changes with the rule (live, all banks):**
| Rule | Median peers | Banks with < 10 peers |
|---|---|---|
| Same state + same UBPR-style band | 32 | 17% |
| Same FDIC region + band | 207 | 0% |

---

## 4. Community bank innovation (public research)

Verified sources read for this phase:
- **CSBS 2025 Annual Survey of Community Banks** ([link](https://www.csbs.org/2025-csbs-annual-survey)): technology implementation and its cost ranked as the **#2 risk** community bankers face. E-signature and remote deposit capture rated most important (~62% "extremely/very important"). 33.7% cited a fintech partnership for digital transformation. Plans to use AI for customer support rose to 47% (+16 points since 2024). About 41% cited hiring and keeping tech talent as an obstacle.
- **Federal Reserve, "Community Bank Access to Innovation through Partnerships" (2021)** ([PDF](https://www.federalreserve.gov/publications/files/community-bank-access-to-innovation-through-partnerships-202109.pdf)): three partnership types (operational technology, customer-oriented, front-end fintech). Partnerships work best with (1) a *commitment to innovation* across the bank, (2) *aligned priorities* with the fintech, and (3) a *thoughtful approach to technical connections*. It explicitly frames community banks' edge as "high-touch and high-tech."
- **FDIC 2020 Community Banking Study** ([link](https://www.fdic.gov/community-banking-research-program)): includes a chapter on community banks' adoption of new technologies.
- **What separates leaders from laggards** (synthesized from the above): leaders fund innovation deliberately, run a repeatable vendor/pilot process, measure results, and manage third-party risk as part of the process, not as an afterthought. Laggards treat technology as a cost center and stay locked into one vendor stack.
- **The investment "J-curve":** technology spend raises noninterest expense, and the efficiency ratio, before savings show up. The tool should present a high efficiency ratio together with expense trends instead of calling it simply "bad."

To verify in Milestone 3 (when writing the memo prompt): Cornerstone Advisors *What's Going On in Banking 2026*, plus McKinsey and BCG fintech reports. I found references to them but didn't read primary text this phase, so I won't cite numbers from them yet.

---

## 5. Maturity models and readiness assessments (public practice)

- **Logic model** (W.K. Kellogg Foundation *Logic Model Development Guide*, public): inputs → activities → outputs → outcomes → impact. A standard way to structure "what you invest, what you do, what you produce, what changes."
- **Capability maturity levels** (CMMI): Initial → Managed → Defined → Quantitatively Managed → Optimizing. The standard idea that maturity is about how *repeatable and measured* a practice is, not just whether it exists.
- **Deloitte Digital Maturity Model** ([link](https://www.deloitte.com/us/en/industries/financial-services/articles/digital-banking-maturity-report.html)): assesses dimensions like customer, strategy, technology, operations, and organization & culture. Deloitte's *Digital Banking Maturity* survey benchmarks banks globally.
- **Behaviorally anchored answers:** good self-assessments describe each level as an observable behavior ("we have a written pilot process with go/no-go criteria") rather than asking "rate yourself 1–4." That cuts down self-report inflation.

### Proposed assessment (original wording; logic-model order per your choice)
Six dimensions, 3 questions each (18 total, about 5 minutes):

| # | Dimension (original name) | What it asks about |
|---|---|---|
| 1 | **Funding & Talent** | Money set aside for new technology, tech skills on staff and on the board |
| 2 | **Delivery Engine** | How an idea becomes a pilot and then a launch: vendor selection steps, pilots with success criteria, teams across departments |
| 3 | **Digital Offerings** | What customers can actually do digitally today: account opening, lending, small-business tools, live partnerships |
| 4 | **Financial Payoff** | Measurable savings or revenue from technology (see open question 2) |
| 5 | **People & Change Appetite** | Leadership's appetite for calculated risk, staff empowerment, how failed pilots are treated |
| 6 | **Risk, Data & Oversight** | Third-party risk review, data readiness for AI, KPI tracking and board reporting, AI use policy |

**Maturity scale (original names):** 1 Getting Started · 2 Building · 3 Scaling · 4 Leading.

**Scoring:** every answer choice is a concrete behavior worth 1–4 points. Dimension score = average of its questions. Overall readiness index = (average − 1) ÷ 3 × 100, on a 0–100 scale. A radar chart shows the six dimension scores.

I'll draft the full question bank and rubric for your approval at the start of Milestone 3, and confirm none of it echoes the internal guideline.

---

## 6. What already exists

| Tool | What it does | Gap our tool fills |
|---|---|---|
| FFIEC UBPR (free) | Regulator-standard ratios vs. national asset-size peers | No custom peers, no qualitative readiness, not friendly for non-bankers |
| FDIC BankFind Suite peer comparison (free) | Custom peer comparisons of call report data | No scoring, no narrative, no recommendations |
| BankingLENS, S&P Capital IQ Pro, FedFis (mostly paid) | Professional peer analytics | Paid; financial only; no innovation readiness |
| Deloitte Digital Banking Maturity (survey) | Global digital maturity benchmark | Large banks; not self-serve for a single community bank |
| Fiskil Open Finance Readiness (free) | 5-minute readiness self-assessment for banks/credit unions | Narrow (Section 1033 open banking); no financial benchmarking |

**What's different about ours:** it combines live public peer benchmarking, a qualitative readiness self-assessment, and an AI-written board-ready memo that connects the two. It's free and built for a single community bank in minutes.

---

## 7. How the Big 4 talk about AI and digital in banking

- **Deloitte, 2026 Banking & Capital Markets Outlook** ([link](https://www.deloitte.com/us/en/insights/industry/financial-services/financial-services-industry-outlooks/banking-industry-outlook/2026.html)): "move beyond isolated AI projects" and pilots; a unified AI vision; clear **ownership and governance**; a **hub-and-spoke** AI center of excellence; **AI-ready data** as the foundation; agentic AI with humans in the loop; discipline on ROI; integrated defenses against AI-enabled fraud.
- **KPMG, 2026 Banking Technology Survey** ([link](https://kpmg.com/us/en/media/news/2026-banking-technology-survey.html)): 80% of banking executives expect AI to significantly disrupt their business within 3–5 years; 84% are increasing cybersecurity spend because of AI risks; acquiring data/analytics/AI capability is the top tech objective in M&A (67%).
- **PwC:** frames AI as a productivity driver (its 2026 AI Jobs Barometer cites 23% productivity growth in financial services).
- **EY:** not yet reviewed in depth; will check before writing the memo prompt.

**Vocabulary for the memo:** "operating model," "move from pilots to scale," "AI-ready data," "governance and ownership," "value realization / ROI," "third-party risk," "quick wins in the first 90 days," "roadmap."

---

## 8. Gemini API (free tier)

- **Package:** `google-genai` · **Key env var:** `GEMINI_API_KEY` · **Get a key:** Google AI Studio (aistudio.google.com) → Get API key. No card needed.
- **Call pattern (current official quickstart):**
  ```python
  from google import genai
  client = genai.Client()  # reads GEMINI_API_KEY
  result = client.interactions.create(model="gemini-4-hydrogen", input="...")
  print(result.output_text)
  ```
- **Free-tier text models** (from the official pricing page): `gemini-4-hydrogen`, `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-2.5-flash-lite`. The top models (Gemini 4 Carbon, Neon) are not free.
- **Recommendation:** `gemini-4-hydrogen`. It's stable (not preview), free, the default in Google's quickstart, and strong at structured business writing. Fallback: `gemini-3.5-flash-lite` (lighter and faster; its limits are separate from Hydrogen's). Final fallback: a saved demo memo.
- **Limits:** per project (not per key), measured as RPM / TPM / RPD; daily limits reset at midnight Pacific. Exact free-tier numbers for these models show up only inside AI Studio, so we'll read them after you create the key. One memo is one request, so limits won't matter for demos.
- **Privacy note:** on the free tier, Google may use prompts to improve its products. That's acceptable here (public FDIC data plus self-reported answers), but the app will tell users not to enter confidential information.

---

## Hosting note: Streamlit Community Cloud
Free for public apps; 690 MB–2.7 GB memory; **sleeps after 12 hours without traffic**; `*.streamlit.app` subdomain; deploys on every git push ([guide](https://fastero.com/blog/streamlit-community-cloud)). Plan: wake the app before the event, and demo mode ships the snapshot inside the repo so it doesn't need the API.

---

## Recommended design (for your approval)

**Metrics (8):** efficiency ratio (headline), ROA, ROE, NIM, noninterest expense / avg assets, loan-to-deposit, deposit growth YoY, plus total assets for context.
- Headline efficiency ratio = **trailing four quarters** (sum of last 4 `EEFFQ` ÷ sum of last 4 `IEFFQ`). It smooths quarter-to-quarter noise, and it's what analysts usually quote. Colony: 106,486 ÷ 166,163 = **64.1%**. The trend chart shows each quarter.
- We compute efficiency, loan-to-deposit and deposit growth ourselves, with tests that match FDIC's published ratios. ROA/ROE/NIM/expense-to-assets come from FDIC's quarterly fields, because they need average-balance data. Tests confirm we read the right fields and units.

**Peer group rules:**
1. Asset band (UBPR-aligned): under $100M · $100–300M · $300M–1B · $1–3B · $3–10B. Over $10B shows a "larger than a typical community bank" note.
2. Geography: same state → if fewer than 10 peers, the bank's FDIC region → if still fewer than 10, national. The screen says which rule was used and the peer count.
3. Exclude: the bank itself, credit-card and trust specialists, banks with invalid ratios.
4. You can override the band and region with sliders/dropdowns.

**Edge cases planned:** search with no match (suggestions + "try fewer words"), fewer than 8 quarters (de novo badge, use what exists), missing quarters (gaps shown, not filled), M&A jumps (flag), tiny peer groups (auto-widen + warning).
