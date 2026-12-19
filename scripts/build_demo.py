"""Build data/demo/demo_banks.json: 3 real banks with saved FDIC data, SAMPLE self-assessment answers,
and a pre-written memo, so the demo runs with no internet.

Run from the project root:  .venv/bin/python -m scripts.build_demo
The self-assessment answers are illustrative samples, NOT answers provided by these banks.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from bank_tool import assessment, data_store, fdic, memo
from bank_tool import peers as P
from bank_tool.benchmark import benchmark

OUT = Path(__file__).resolve().parent.parent / "data" / "demo" / "demo_banks.json"

# (search name, state, sample answers for the 16 non-auto questions in order, one-line story)
DEMO = [
    ("Classic City", "GA", [3, 3, 2, 3, 3, 3, 4, 3, 3, 3, 4, 3, 4, 3, 3, 3],
     "Founded in 2020 in Athens. A young bank running one of the leanest operations among its peers."),
    ("Oconee State", "GA", [2, 2, 1, 2, 2, 2, 3, 2, 2, 2, 2, 2, 2, 2, 2, 1],
     "Founded in 1960 in Watkinsville, a bank with a high cost base vs. same-size Georgia peers."),
    ("Colony", "GA", [3, 2, 2, 2, 3, 2, 3, 2, 2, 4, 3, 2, 3, 2, 1, 2],
     "A $3.6B Georgia bank that grew by acquisition; peers widen to the FDIC Atlanta region."),
]


def main() -> None:
    load_dotenv(".env")
    history, _ = data_store.load_history(prefer_live=False)
    universe = P.universe_metrics(history)
    manual = [q.id for q in assessment.all_questions() if q.answers]
    banks = []
    for name, state, sample, story in DEMO:
        inst = fdic.search_banks(name, state).iloc[0]
        cert = int(inst.CERT)
        fin = fdic.get_bank_financials(cert)
        b = benchmark(universe, cert)
        answers = dict(zip(manual, sample))
        answers.update(assessment.auto_answers(b["pct_by_key"]))
        result = assessment.score(answers)
        as_of = fin["date"].max().strftime("%b %d, %Y")
        bench = {"bank": inst.NAME, "cert": cert, "rule": b["rule"], "n_peers": len(b["peers"]),
                 "metrics": b["rows"], "as_of": as_of}
        ctx = memo.build_context(bench, result, assessment.gaps(result), assessment.say_do_gap(answers))
        text, note = memo.make_memo(ctx)
        print(f"{inst.NAME}: index {result['index']:.0f}, ER pct {b['pct_by_key']['efficiency_ratio']:.0f}, {note}",
              file=sys.stderr)
        banks.append({
            "institution": {k: (v.item() if hasattr(v, "item") else v) for k, v in inst.to_dict().items()},
            "financials": json.loads(fin.drop(columns=["date"]).to_json(orient="records")),
            "sample_answers": answers, "story": story,
            "memo": text, "memo_note": f"Saved demo memo ({note})",
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"snapshot": data_store.latest_snapshot_file().name, "banks": banks}, indent=1))
    print(f"Wrote {OUT} ({OUT.stat().st_size // 1024} KB)", file=sys.stderr)


if __name__ == "__main__":
    main()
