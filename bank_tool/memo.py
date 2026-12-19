"""Executive memo: Gemini when a key is available, otherwise a rules-based memo built from the same facts.

The facts (numbers, percentiles, scores) always come from our own calculations. The AI only
writes prose around them, and the prompt forbids inventing numbers.
"""
from __future__ import annotations

import os
import re

DISCLAIMER = ("AI-generated draft for discussion only. Not financial, investment, or regulatory advice. "
              "Figures are from public FDIC Call Report data; readiness scores are self-reported.")
# Flash-lite first: it answers in ~3s; the larger model often hangs on 503s until the 30s timeout.
MODELS = ["gemini-3.5-flash-lite", "gemini-4-hydrogen"]

# 90-day starter actions per dimension (original wording; generic consulting practice).
PLAYBOOK = {
    "Funding & Talent": ("Set aside a dedicated innovation budget line and name one accountable owner.",
                         "Days 1-30: size a pilot budget; 31-60: assign an owner and backup; 61-90: board briefing on the plan."),
    "Delivery Engine": ("Stand up a simple intake → pilot → go/no-go process for every new tool.",
                        "Days 1-30: one-page intake form; 31-60: run the next vendor through it; 61-90: review and adjust."),
    "Digital Offerings": ("Pick one customer journey (account opening or small-business lending) and make it fully digital.",
                          "Days 1-30: map today's steps and drop-off; 31-60: shortlist 2-3 vendors; 61-90: launch a limited pilot."),
    "Financial Payoff": ("Attach a measurable cost or revenue target to every technology project.",
                         "Days 1-30: baseline cost per account and per loan; 31-60: set targets for live projects; 61-90: first results report."),
    "People & Change Appetite": ("Make it safe to run small, well-designed tests.",
                                 "Days 1-30: open an idea channel for staff; 31-60: pick 2 ideas to pilot; 61-90: share lessons bank-wide."),
    "Risk, Data & Oversight": ("Get data and vendor oversight ready before scaling AI or fintech partnerships.",
                               "Days 1-30: inventory key data sources; 31-60: risk-tier current fintech vendors; 61-90: draft an AI use policy."),
}


def build_context(bench: dict, result: dict, gap_list, say_do: float | None) -> dict:
    return {"bank": bench["bank"], "as_of": bench["as_of"], "peer_rule": bench["rule"],
            "n_peers": bench["n_peers"], "metrics": bench["metrics"], "result": result,
            "gaps": gap_list, "say_do_gap": say_do}


def _facts(ctx: dict) -> str:
    lines = [f"Bank: {ctx['bank']} (FDIC data as of {ctx['as_of']})",
             f"Peer group: {ctx['n_peers']} banks, {ctx['peer_rule']}", "Financial benchmark:"]
    for m in ctx["metrics"]:
        pct = "" if m["Percentile"] == "-" else f", percentile {m['Percentile']} (100 = best)"
        lines.append(f"- {m['Metric']}: {m['This bank']} vs peer median {m['Peer median']}{pct}")
    r = ctx["result"]
    lines.append(f"Readiness index: {r['index']:.0f}/100 ({r['level']})")
    for d in r["dimensions"].values():
        s = "not answered" if d["score"] is None else f"{d['score']:.2f}/4 ({d['level']})"
        lines.append(f"- {d['name']}: {s}")
    lines.append("Weakest dimensions: " + ", ".join(f"{n} ({s:.2f})" for n, s in ctx["gaps"]))
    if ctx["say_do_gap"] is not None and ctx["say_do_gap"] >= 1.5:
        lines.append("Note: the bank reports measured technology payoff, but its FDIC efficiency/ROA "
                     "percentiles are weak versus peers.")
    return "\n".join(lines)


def _ideas(ctx: dict) -> str:
    return "\n".join(f"- {n}: {PLAYBOOK[n][0]} {PLAYBOOK[n][1]}" for n, _ in ctx["gaps"])


def build_prompt(ctx: dict) -> str:
    return f"""You are a technology consultant writing a one-page memo to a community bank's CEO.
Use ONLY the facts below. Do not invent any number, bank name, or statistic. Quote numbers exactly as given.
A high efficiency ratio can reflect a period of technology investment, so don't call it simply "bad".

FACTS
{_facts(ctx)}

STARTER IDEAS FOR THE WEAKEST AREAS (adapt and make specific; don't copy verbatim)
{_ideas(ctx)}

Rules: plain English a busy CEO can skim. Never describe the memo itself. Each 90-day step must be a
concrete action someone could put on a calendar (e.g. "list every system that holds customer data"),
not a vague verb like "optimize" or "audit frameworks". Tie at least one recommendation to the
efficiency ratio gap.

Write in markdown with these exact headings:
## Executive summary
(exactly 3 sentences)
## Where the bank stands vs. peers
(3-4 bullets citing the real numbers above)
## Top 3 gaps
(one bullet per weakest dimension, saying why it matters)
## Recommendations and 90-day plan
(3 numbered recommendations, each with Days 1-30 / 31-60 / 61-90 steps)
Keep it under 400 words."""


def generate_ai(prompt: str, api_key: str | None = None) -> tuple[str | None, str]:
    """Try each Gemini model. Returns (text or None, note about what happened)."""
    api_key = api_key or os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None, "No Gemini API key configured"
    try:
        from google import genai
        from google.genai import types
        # Fail fast: on 503 "high demand" the SDK's default retries take ~2 minutes; move to the next model instead.
        client = genai.Client(api_key=api_key, http_options=types.HttpOptions(
            timeout=30_000, retry_options=types.HttpRetryOptions(attempts=1)))
    except Exception as e:  # pragma: no cover - import/config failure
        return None, f"Gemini client unavailable ({type(e).__name__})"
    last = ""
    for model in MODELS:
        try:
            r = client.interactions.create(model=model, input=prompt)
            text = (getattr(r, "output_text", None) or "").strip()
            if text:
                return text, f"Written by {model}"
            last = "empty response"
        except Exception as e:
            last = type(e).__name__
    return None, f"Gemini unavailable ({last})"


def template_memo(ctx: dict) -> str:
    """Deterministic memo from the same facts, used when Gemini is unavailable."""
    metrics = {m["Metric"]: m for m in ctx["metrics"]}
    er = next((m for k, m in metrics.items() if k.startswith("Efficiency")), None)
    roa = next((m for k, m in metrics.items() if k.startswith("Return on assets")), None)
    r = ctx["result"]
    weakest = ctx["gaps"][0][0] if ctx["gaps"] else None

    def pct_word(m):
        if not m or m["Percentile"] == "-":
            return "not ranked"
        p = float(m["Percentile"])
        return ("top quartile" if p >= 75 else "above the peer median" if p >= 50
                else "below the peer median" if p >= 25 else "bottom quartile")

    summary = [
        f"{ctx['bank']} scores {r['index']:.0f}/100 on innovation readiness ({r['level']}), based on its self-assessment.",
        f"Against {ctx['n_peers']} peers, its efficiency ratio of {er['This bank'] if er else 'n/a'} is in the "
        f"{pct_word(er)} (peer median {er['Peer median'] if er else 'n/a'}), and ROA is {pct_word(roa)}.",
        f"The biggest opportunity is {weakest}, where focused 90-day steps can build momentum." if weakest
        else "Completing the self-assessment will show where to focus first.",
    ]
    out = ["## Executive summary", " ".join(summary), "", "## Where the bank stands vs. peers"]
    out.append(f"*Peer group: {ctx['peer_rule']}.*")
    for m in ctx["metrics"]:
        pct = "" if m["Percentile"] == "-" else f" (percentile {m['Percentile']})"
        out.append(f"- **{m['Metric']}:** {m['This bank']} vs. peer median {m['Peer median']}{pct}")
    if ctx["say_do_gap"] is not None and ctx["say_do_gap"] >= 1.5:
        out.append("- **Check:** the bank reports measured technology payoff, but FDIC efficiency and ROA "
                   "rank weak vs. peers. Worth confirming how savings are measured.")
    out += ["", "## Top 3 gaps"]
    for name, s in ctx["gaps"]:
        out.append(f"- **{name}** ({s:.2f} of 4)")
    out += ["", "## Recommendations and 90-day plan"]
    for i, (name, _) in enumerate(ctx["gaps"], 1):
        rec, plan = PLAYBOOK[name]
        out.append(f"{i}. **{rec}** {plan}")
    return "\n".join(out)


# Numbers the memo structure itself uses (scale, plan days, list counts), not data claims.
_STRUCTURAL = {"0", "1", "2", "3", "4", "30", "31", "60", "61", "90", "100"}
_NUM = re.compile(r"(?<![A-Za-z])\d+(?:\.\d+)?")


def unverified_numbers(text: str, ctx: dict) -> list[str]:
    """Numbers in the memo that don't appear in the facts we gave the AI (hallucination check)."""
    allowed = set(_NUM.findall(_facts(ctx) + " " + ctx["as_of"])) | _STRUCTURAL
    allowed |= {a.rstrip("0").rstrip(".") for a in allowed if "." in a}  # 3.10 -> 3.1
    return sorted({n for n in _NUM.findall(text) if n not in allowed and n.rstrip("0").rstrip(".") not in allowed})


def make_memo(ctx: dict, api_key: str | None = None) -> tuple[str, str]:
    """Returns (markdown memo, source note). AI text with any unverified number is discarded."""
    text, note = generate_ai(build_prompt(ctx), api_key)
    if text:
        bad = unverified_numbers(text, ctx)
        if not bad:
            return text, note + " · every number checked against FDIC data"
        note = f"AI memo contained numbers not in the data ({', '.join(bad[:5])})"
    return template_memo(ctx), f"{note}; showing the rules-based memo built from the same data"
