"""Original readiness self-assessment: 6 dimensions x 3 questions, scored 1-4.

Structure follows the public logic-model idea (inputs -> activities -> outputs -> outcomes)
plus two enabling dimensions. Wording and rubric are original (see docs/assessment-draft.md).
"""
from __future__ import annotations

from dataclasses import dataclass

from bank_tool.peers import quartile_score

LEVELS = {1: "Getting Started", 2: "Building", 3: "Scaling", 4: "Leading"}


@dataclass(frozen=True)
class Question:
    id: str
    text: str
    answers: tuple[str, str, str, str] | None  # None = auto-scored from FDIC data
    auto_metric: str | None = None


DIMENSIONS: dict[str, tuple[str, list[Question]]] = {
    "funding": ("Funding & Talent", [
        Question("1.1", "How is money for new technology decided?", (
            "Only when something breaks or a vendor contract renews",
            "Requested project by project, with no set amount",
            "A yearly technology budget line that includes some new initiatives",
            "A protected multi-year amount for new capabilities, reviewed against results")),
        Question("1.2", "Who on staff can evaluate and run new technology?", (
            "We rely entirely on our core provider and outside vendors",
            "One or two people handle it alongside their main jobs",
            "A dedicated person or small team owns digital/technology projects",
            "A dedicated team plus data/analytics skills, with ongoing training")),
        Question("1.3", "How much technology experience does the board have?", (
            "None; tech topics rarely reach the board",
            "Directors get occasional vendor or management briefings",
            "At least one director has meaningful tech or digital experience",
            "Tech expertise on the board, plus a committee or standing agenda item for it")),
    ]),
    "delivery": ("Delivery Engine", [
        Question("2.1", "When the bank considers a new tool or fintech, what happens?", (
            "Whoever hears about it decides informally",
            "A few demos, then a decision by one executive",
            "A defined problem statement, a shortlist, demos, and reference checks",
            "A repeatable intake → shortlist → pilot → go/no-go process that every project uses")),
        Question("2.2", "How are new tools tested before a full rollout?", (
            "They go live for everyone at once",
            "Staff try them informally first",
            "Limited pilots with a small group of customers or staff",
            "Pilots with written success measures and a deadline to scale or stop")),
        Question("2.3", "Who works on a new initiative?", (
            "One department, with others told at launch",
            "IT plus the requesting department",
            "A group that includes compliance and operations from the start",
            "A standing cross-department team with a named business owner")),
    ]),
    "offerings": ("Digital Offerings", [
        Question("3.1", "Opening an account:", (
            "In a branch only",
            "Online application, finished in a branch",
            "Fully online for consumers",
            "Fully online for consumers and small businesses, in minutes")),
        Question("3.2", "Loans:", (
            "Paper or branch applications",
            "Online application, manual processing",
            "Online application with automated document collection or decisioning for some products",
            "Mostly digital start to finish, including small-business loans")),
        Question("3.3", "Partnerships beyond the core provider:", (
            "None; everything comes from our core provider",
            "One or two add-on vendors (for example, mobile banking from a second provider)",
            "Several live fintech integrations customers use",
            "A partnership strategy with integrations that create new revenue or customer segments")),
    ]),
    "payoff": ("Financial Payoff", [
        Question("4.1", "Efficiency ratio vs. peers (from FDIC data)", None, "efficiency_ratio"),
        Question("4.2", "Return on assets vs. peers (from FDIC data)", None, "roa"),
        Question("4.3", "Can you point to measured savings or revenue from a technology project in the last 2 years?", (
            "No",
            "We believe so, but it wasn't measured",
            "Yes, for at least one project, with numbers",
            "Yes, routinely, and the results shape the next budget")),
    ]),
    "people": ("People & Change Appetite", [
        Question("5.1", "When a pilot fails, what usually happens?", (
            "We avoid trying similar things again",
            "It's quietly dropped",
            "We discuss what we learned",
            "Lessons are written up and shared, and nobody is penalized for a well-run test")),
        Question("5.2", "Where do new ideas come from?", (
            "Mostly vendors' sales pitches",
            "Senior leadership",
            "Staff and customers too, through informal channels",
            "A regular channel (suggestion program, customer panel, internal data) that feeds the project pipeline")),
        Question("5.3", "How would you describe leadership's attitude toward new technology?", (
            "Wait until it's proven at many other banks",
            "Open to it, but cautious about cost and risk",
            "Actively looking for opportunities with clear limits",
            "A stated priority with targets, communicated to all staff")),
    ]),
    "risk": ("Risk, Data & Oversight", [
        Question("6.1", "How are fintech and vendor risks reviewed?", (
            "Only at contract signing, if at all",
            "A standard checklist",
            "A risk-tiered review (security, financial strength, compliance) before and during the relationship",
            "Risk-tiered reviews plus ongoing monitoring that's built into the pilot process")),
        Question("6.2", "How ready is your data for analytics or AI?", (
            "Data is locked in separate systems; reports are built by hand",
            "Some automated reports from the core",
            "A central place where key data can be combined and analyzed",
            "Clean, governed data that analytics and AI tools already use")),
        Question("6.3", "How does leadership track technology and innovation results?", (
            "It doesn't, specifically",
            "Project status updates",
            "A few KPIs (adoption, cost savings) reviewed regularly",
            "A KPI dashboard reported to the board, with an AI and technology use policy")),
    ]),
}


def all_questions() -> list[Question]:
    return [q for _, qs in DIMENSIONS.values() for q in qs]


def auto_answers(percentiles: dict[str, float | None]) -> dict[str, int | None]:
    """Score the auto questions from peer percentiles keyed by metric (e.g. 'efficiency_ratio')."""
    return {q.id: quartile_score(percentiles.get(q.auto_metric))
            for q in all_questions() if q.auto_metric}


def score(answers: dict[str, int | None]) -> dict:
    """answers: question id -> 1..4 (None/missing = skipped).

    Returns per-dimension mean (None if every question skipped), level name,
    and overall index 0-100 = (mean of answered dimensions - 1) / 3 * 100.
    """
    dims = {}
    for key, (name, qs) in DIMENSIONS.items():
        vals = [answers.get(q.id) for q in qs]
        vals = [v for v in vals if v is not None]
        for v in vals:
            if v not in (1, 2, 3, 4):
                raise ValueError(f"Answer must be 1-4, got {v}")
        mean = sum(vals) / len(vals) if vals else None
        dims[key] = {"name": name, "score": mean, "answered": len(vals), "level": level_for(mean)}
    scored = [d["score"] for d in dims.values() if d["score"] is not None]
    overall_mean = sum(scored) / len(scored) if scored else None
    index = None if overall_mean is None else round((overall_mean - 1) / 3 * 100, 1)
    return {"dimensions": dims, "overall_mean": overall_mean, "index": index, "level": level_for(overall_mean)}


def level_for(mean: float | None) -> str | None:
    """1.0-1.74 Getting Started, 1.75-2.49 Building, 2.5-3.24 Scaling, 3.25-4 Leading."""
    if mean is None:
        return None
    if mean < 1.75:
        return LEVELS[1]
    if mean < 2.5:
        return LEVELS[2]
    if mean < 3.25:
        return LEVELS[3]
    return LEVELS[4]


def gaps(result: dict, n: int = 3) -> list[tuple[str, float]]:
    """Lowest-scoring dimensions, weakest first."""
    dims = [(d["name"], d["score"]) for d in result["dimensions"].values() if d["score"] is not None]
    return sorted(dims, key=lambda t: t[1])[:n]


def say_do_gap(answers: dict[str, int | None]) -> int | None:
    """Self-reported payoff (4.3) minus average FDIC-based payoff (4.1, 4.2). Positive = claims exceed numbers."""
    claimed = answers.get("4.3")
    auto = [answers.get(q) for q in ("4.1", "4.2") if answers.get(q) is not None]
    if claimed is None or not auto:
        return None
    return round(claimed - sum(auto) / len(auto), 2)
