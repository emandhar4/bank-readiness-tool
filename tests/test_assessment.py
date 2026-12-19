import pytest

from bank_tool import assessment as a


def test_question_bank_shape():
    assert len(a.DIMENSIONS) == 6
    qs = a.all_questions()
    assert len(qs) == 18
    assert len({q.id for q in qs}) == 18
    for q in qs:
        assert (q.answers is None) == (q.auto_metric is not None)
        if q.answers:
            assert len(q.answers) == 4


def test_all_ones_is_zero_all_fours_is_100():
    ids = [q.id for q in a.all_questions()]
    assert a.score({i: 1 for i in ids})["index"] == 0.0
    r = a.score({i: 4 for i in ids})
    assert r["index"] == 100.0 and r["level"] == "Leading"


def test_dimension_mean_and_index():
    answers = {q.id: 2 for q in a.all_questions()}
    answers.update({"1.1": 4, "1.2": 4, "1.3": 1})  # funding mean = 3.0
    r = a.score(answers)
    assert r["dimensions"]["funding"]["score"] == 3.0
    # overall mean = (3 + 2*5) / 6 = 2.1667 -> index 38.9
    assert r["index"] == 38.9
    assert r["level"] == "Building"


def test_skipped_questions_ignored():
    r = a.score({"1.1": 4})
    assert r["dimensions"]["funding"]["score"] == 4.0
    assert r["dimensions"]["funding"]["answered"] == 1
    assert r["dimensions"]["risk"]["score"] is None
    assert r["index"] == 100.0


def test_empty_answers():
    r = a.score({})
    assert r["index"] is None and r["level"] is None


def test_invalid_answer_rejected():
    with pytest.raises(ValueError):
        a.score({"1.1": 5})


def test_level_boundaries():
    assert a.level_for(1.74) == "Getting Started"
    assert a.level_for(1.75) == "Building"
    assert a.level_for(2.5) == "Scaling"
    assert a.level_for(3.25) == "Leading"


def test_auto_answers_from_percentiles():
    auto = a.auto_answers({"efficiency_ratio": 24.0, "roa": 80.0})
    assert auto == {"4.1": 1, "4.2": 4}
    assert a.auto_answers({}) == {"4.1": None, "4.2": None}


def test_gaps_weakest_first():
    answers = {q.id: 3 for q in a.all_questions()}
    answers.update({"6.1": 1, "6.2": 1, "6.3": 1, "2.1": 2})
    g = a.gaps(a.score(answers), 2)
    assert g[0][0] == "Risk, Data & Oversight"
    assert g[1][0] == "Delivery Engine"


def test_say_do_gap():
    assert a.say_do_gap({"4.1": 1, "4.2": 2, "4.3": 4}) == 2.5
    assert a.say_do_gap({"4.3": 4}) is None
