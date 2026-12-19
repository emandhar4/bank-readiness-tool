# Spot-check vs. the FDIC website (Dec 19, 2026)

**Method:** On the FDIC's BankFind Suite website (Financial Reporting, then the *Performance and Condition Ratios* report, period 09/30/2026), I wrote down the official ratios for two Georgia banks. Then I calculated the same figures with this tool's own code from the FDIC API.

- **Efficiency ratio** is our formula (noninterest expense ÷ (net interest income + noninterest income)) applied to Q1–Q3 2026 summed.
- **Loan-to-deposit** is our formula (net loans ÷ deposits).
- The other figures are the API's year-to-date fields.

The website only shows year-to-date figures, so this compares year-to-date numbers. The app's quarterly figures are checked separately by unit tests against the FDIC's own quarterly ratios (`tests/test_metrics.py`).

| Bank (CERT) | Metric | FDIC website | This tool | Result |
|---|---|---|---|---|
| Classic City Bank (59219) | Efficiency ratio | 38.77% | 38.77% | ✅ |
| | Return on assets | 2.15% | 2.15% | ✅ |
| | Return on equity | 19.95% | 19.95% | ✅ |
| | Net interest margin | 4.82% | 4.82% | ✅ |
| | Noninterest expense / avg assets | 1.87% | 1.87% | ✅ |
| | Net loans / deposits | 69.07% | 69.07% | ✅ |
| | Total assets ($K) | 331,834 | 331,834 | ✅ |
| Oconee State Bank (18143) | Efficiency ratio | 71.94% | 71.94% | ✅ |
| | Return on assets | 0.89% | 0.89% | ✅ |
| | Return on equity | 9.70% | 9.70% | ✅ |
| | Net interest margin | 4.23% | 4.23% | ✅ |
| | Noninterest expense / avg assets | 3.49% | 3.49% | ✅ |
| | Net loans / deposits | 82.06% | 82.06% | ✅ |
| | Total assets ($K) | 750,867 | 750,867 | ✅ |

**Result: 14 of 14 match to two decimals.**

Note: the app's headline efficiency ratio is the *last 4 quarters* (Classic City 40.0%, Oconee 72.5%), so it differs slightly from these 9-month year-to-date figures by design.
