import pytest

from app.exercises import BadResponse, mark, view
from app.models import Progress

MC = {"id": "q1", "type": "multiple_choice", "options": ["甲", "乙", "丙"], "answer": 1}
GAP = {"id": "q2", "type": "gap_fill", "text": "我{1}城市规划{2}感兴趣。", "answers": {1: ["对", "对于"], 2: ["很"]}}
WO = {"id": "q3", "type": "word_order", "tokens": ["作为", "博士生", "林晓", "负责"],
      "alternatives": [["林晓", "作为", "博士生", "负责"]]}


def test_multiple_choice_and_true_false():
    assert mark(MC, {"choice": 1})["correct"]
    assert mark(MC, {"choice": "0"})["score"] == 0
    tf = {"id": "t", "type": "true_false", "statement": {"zh": "对"}, "answer": "not_mentioned"}
    assert mark(tf, {"choice": "not_mentioned"})["correct"]
    assert mark({**tf, "answer": True}, {"choice": "true"})["correct"]
    with pytest.raises(BadResponse):
        mark(MC, {"choice": 5})


def test_gap_fill_ignores_punctuation_and_width():
    r = mark(GAP, {"gaps": {"1": " 对于。", "2": "非常"}})
    assert r["parts"] == {"1": True, "2": False} and r["score"] == 0.5
    assert r["solution"][0] == "我对城市规划很感兴趣。"


def test_matching_and_orders():
    m = {"id": "m", "type": "matching", "pairs": [["博士", "PhD"], ["教授", "professor"]]}
    assert mark(m, {"pairs": {"0": "0", "1": ""}})["score"] == 0.5
    assert mark(WO, {"order": [2, 0, 1, 3]})["correct"]          # the alternative order
    assert not mark(WO, {"order": [1, 0, 2, 3]})["correct"]
    with pytest.raises(BadResponse):
        mark(WO, {"order": [0, 0, 1, 2]})
    so = {"id": "s", "type": "sentence_order", "sentences": ["一", "二", "三"]}
    assert mark(so, {"order": [0, 2, 1]})["score"] == pytest.approx(1 / 3, abs=0.001)


def test_view_is_stable_and_has_no_answers():
    v1, v2 = view(WO, "7:1"), view(WO, "7:1")
    assert v1 == v2
    first = "".join(t for _, t in v1["tokens"])
    assert first not in ("作为博士生林晓负责", "林晓作为博士生负责")
    assert "answer" not in view(MC, "x") and "answers" not in view(GAP, "x")


def test_select_word():
    sw = {"id": "w", "type": "select_word", "tokens": ["图书馆", "将", "暂停", "开放"], "answer": 2}
    assert mark(sw, {"choice": 2})["correct"] and mark(sw, {"choice": 3})["score"] == 0
    assert mark({**sw, "answer": [2, 3]}, {"choice": 3})["correct"]
    assert mark(sw, {"choice": 0})["solution"] == ["暂停"]
    v = view(sw, "x")
    assert v["tokens"] == list(enumerate(sw["tokens"])) and "answer" not in v   # sentence order kept
    with pytest.raises(BadResponse):
        mark(sw, {"choice": 4})


def test_unit_pages(signed_in):
    for part in ("intro", "vocab", "skill", "reading", "language", "task", "tutor", "extensive", "self-check"):
        r = signed_in.get(f"/unit/1/{part}")
        assert r.status_code == 200, part
    html = signed_in.get("/unit/1/language").data.decode()
    assert 'data-type="gap_fill"' in html and "HSK 六51" in html
    html = signed_in.get("/unit/1").data.decode()
    assert "Overview" in html and "Reading skill" in html and "Text tutor" in html


def test_check_saves_best_score(app, signed_in):
    url = "/unit/1/check/s-q1"
    r = signed_in.post(url, json={"response": {"choice": 1}}).get_json()
    assert r["score"] == 0 and r["solution"]
    r = signed_in.post(url, json={"response": {"choice": 0}}).get_json()
    assert r["correct"] and r["best"] == 1
    signed_in.post(url, json={"response": {"choice": 2}})
    with app.app_context():
        p = Progress.query.filter_by(item_id="s-q1").one()
        assert p.score == 1 and p.attempts == 3
    assert signed_in.post(url, json={"response": "nonsense"}).status_code == 400
    assert signed_in.post("/unit/1/check/nope", json={"response": {}}).status_code == 404
    assert "Best: 100%" in signed_in.get("/unit/1/self-check").data.decode()


def test_self_ratings(app, signed_in):
    r = signed_in.post("/unit/1/self-check", data={"rating-cd1": "3"}, follow_redirects=True)
    assert b"ratings have been saved" in r.data
    with app.app_context():
        assert Progress.query.filter_by(item_id="cd1").one().score == 0.75
