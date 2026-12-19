from bank_tool import assessment as a
from bank_tool import memo, pdf_export

BENCH = {"bank": "Test Bank", "as_of": "Sep 30, 2026", "rule": "$1B-$3B banks in GA", "n_peers": 25,
         "metrics": [{"Metric": "Efficiency ratio", "This bank": "64.09%", "Peer median": "56.29%", "Percentile": "24"},
                     {"Metric": "Return on assets (ROA)", "This bank": "1.20%", "Peer median": "1.49%", "Percentile": "30"},
                     {"Metric": "Loan-to-deposit ratio", "This bank": "83.00%", "Peer median": "89.32%", "Percentile": "-"}]}


def _ctx():
    answers = {q.id: 3 for q in a.all_questions()}
    answers.update({"4.1": 1, "4.2": 2, "4.3": 4, "6.2": 1})
    r = a.score(answers)
    return memo.build_context(BENCH, r, a.gaps(r), a.say_do_gap(answers))


def test_prompt_contains_real_numbers_and_guardrail():
    p = memo.build_prompt(_ctx())
    assert "64.09%" in p and "56.29%" in p and "percentile 24" in p
    assert "Do not invent any number" in p


def test_no_key_falls_back_to_template(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    text, note = memo.make_memo(_ctx(), api_key=None)
    assert "No Gemini API key" in note
    for h in ("## Executive summary", "## Top 3 gaps", "## Recommendations and 90-day plan"):
        assert h in text
    assert "64.09%" in text and "bottom quartile" in text
    assert "Check:" in text  # say-do gap flagged


def test_every_dimension_has_a_playbook():
    names = {n for n, _ in a.DIMENSIONS.values()}
    assert names == set(memo.PLAYBOOK)


def test_pdf_is_valid_and_handles_unicode():
    text, note = memo.make_memo(_ctx(), api_key=None)
    pdf = pdf_export.memo_pdf("Test Bank “Ünicode” → ok", text + "\n- emoji 🏦", memo.DISCLAIMER, note)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 1500
