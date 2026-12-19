# Decisions (plain-English log)

Each entry: what we chose, why, and what an interviewer might ask.

## 1. Python + Streamlit, hosted free on Streamlit Community Cloud
- **Why:** I already know Python. Streamlit turns a script into a mobile-friendly web app without writing any front-end code. Hosting is free and gives a public link for a QR code.
- **Trade-off:** less layout control than a React app, and the free app sleeps after 12 hours without visitors (open it before a demo).
- **Interview Q:** "Why not Power BI or Tableau?" Those can't run a questionnaire, call an AI model, or generate a PDF memo in one flow.

## 2. Data source: the FDIC BankFind Suite API
- Free, public, no key needed today. One request returns every US bank (about 4,300) for a quarter in about 3 seconds.
- **Design:** pull 8 quarters in bulk, cache them, and compute peer statistics locally instead of making one API call per peer bank.
- Field names were checked against the FDIC's own field definitions, not guessed (see RESEARCH.md section 2).
- **Gotcha we handle:** many FDIC fields are year-to-date and reset every Q1. We use the quarterly versions (`EEFFQ`, `ROAQ`, ...) for trends.

## 3. Headline efficiency ratio = trailing four quarters
- Efficiency ratio = noninterest expense ÷ revenue. Example: Colony Bank spent $27.4M to earn $44.4M in Q3 2026, which is 61.6%.
- A single quarter is noisy (one-time costs, seasonality), so the headline adds up the last 4 quarters: 106,486 ÷ 166,163 = **64.1%**. The trend chart still shows each quarter.
- If any of the 4 quarters is missing, we show "n/a" instead of quietly mixing in stale data.

## 4. Which ratios we compute vs. take from the FDIC
- **We compute:** efficiency ratio, loan-to-deposit, deposit growth YoY. Tests prove our numbers match the FDIC's published ratios for all 12 quarters of a real bank.
- **We take from the FDIC:** ROA, ROE, NIM, noninterest expense / average assets. These need average balances that the API doesn't expose cleanly, so recomputing them would add error, not accuracy.

## 5. Edge cases are explicit
- Zero or negative revenue → ratio shows "n/a" (a negative efficiency ratio is meaningless).
- Quarter-over-quarter asset jump > 15% → flagged as a likely acquisition, because deposit growth that quarter is not organic. Real example: Colony Bank's +18.5% in Q4 2025.
- Missing quarters are shown as gaps, never filled in.

## 6. Original assessment, not the internship framework
- The questionnaire follows the public logic-model idea (inputs → activities → outputs → outcomes) but uses my own dimension names, questions, level names, and scoring.
- The "Financial Payoff" dimension is partly scored from the bank's real FDIC percentiles. That way the memo can point out gaps between what a bank says about itself and what its numbers show.

## 7. How peers are chosen
- **Size first:** asset bands match the regulators' UBPR breaks ($100M, $300M, $1B, $3B, $10B), so they're defensible to a banker.
- **Then geography:** same state. If that gives fewer than 10 peers, widen to the bank's FDIC region (6 regions), then nationwide. The screen always says which rule was used.
- **Why 10:** with fewer peers, one bank moves a percentile by 10+ points. Live data: state-only leaves 17% of banks with fewer than 10 peers; the region fallback brings that to 0%.
- **Excluded:** the bank itself, credit-card specialists, and banks with no valid trailing efficiency ratio.
- **Real example:** Colony Bank ($3.6B, GA) has fewer than 10 $3B–$10B peers in Georgia, so it widens to 25 banks in the FDIC Atlanta region. Its 64.1% efficiency ratio vs. a 56.3% peer median puts it at the 24th percentile.

## 8. Percentile rank
- Percentile = % of peers this bank beats, with ties counting half. The direction depends on the metric: for efficiency ratio, lower beats higher.
- Loan-to-deposit isn't ranked, because neither high nor low is "better."

## 9. Speed: a saved snapshot of all banks
- 5 quarters × ~4,300 banks takes ~25 seconds to pull live, which is too slow for a demo.
- We save it as a 1.3 MB compressed file that loads in 0.02 seconds. The app refreshes it automatically when the FDIC publishes a newer quarter, and uses it as a fallback if the API is down.

## 10. Scoring the self-assessment
- 18 original questions in 6 areas; each answer describes a real behavior and is worth 1–4.
- Area score = average of its answers. Overall index = (average area score − 1) ÷ 3 × 100, so all-1s = 0 and all-4s = 100.
- Levels: under 1.75 Getting Started, under 2.5 Building, under 3.25 Scaling, else Leading.
- **Financial Payoff is partly automatic:** the efficiency ratio and ROA percentiles vs. peers become 1–4 by quartile. That keeps one area grounded in real numbers instead of opinion.
- **"Say vs. do" check:** if a bank says it measures technology payoff (question 4.3) but its FDIC numbers rank weak, the tool flags the gap.

## 11. The AI memo
- The tool calculates every number itself. The AI only writes sentences around them, and the prompt forbids inventing numbers.
- Order: Gemini's main free model, then a lighter backup model, then a rules-based memo built from the same facts. The demo never breaks, even without internet AI.
- The memo carries a label saying it is AI-generated and not financial advice. The page warns not to enter confidential information, since free-tier prompts may be used by the provider.
- PDF export uses plain built-in fonts, so it works anywhere. Unusual characters are swapped for safe ones.

*(More entries added each milestone: peer groups, scoring math, the AI prompt, demo mode.)*
