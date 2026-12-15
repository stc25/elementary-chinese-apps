from datetime import date, timedelta

from app import srs
from app.models import WordReview


def test_schedule():
    assert srs.schedule(0, 0, 2.5, "good") == (1, 1, 2.5)
    assert srs.schedule(1, 1, 2.5, "good") == (2, 3, 2.5)
    assert srs.schedule(2, 3, 2.5, "good") == (3, 8, 2.5)
    assert srs.schedule(3, 8, 2.5, "again") == (0, 0, 2.3)
    reps, interval, ease = srs.schedule(2, 10, 1.3, "hard")
    assert interval == 12 and ease == 1.3                  # ease never drops below the minimum
    assert srs.schedule(0, 0, 2.5, "easy")[1] == 4
    assert srs.schedule(5, 300, 2.5, "good")[1] == srs.MAX_INTERVAL
    assert srs.previews(0, 0, 2.5) == {"again": 0, "hard": 1, "good": 1, "easy": 4}


def test_no_words_until_unit_started(signed_in):
    data = signed_in.get("/review/cards").get_json()
    assert data["cards"] == [] and "once you start the unit" in data["message"]
    assert "join your review once you start" in signed_in.get("/dashboard").data.decode()


def test_review_flow(app, signed_in, monkeypatch):
    monkeypatch.setattr(srs, "NEW_PER_DAY", 3)
    signed_in.get("/unit/1/intro")                         # starting the unit adds its words
    cards = signed_in.get("/review/cards").get_json()["cards"]
    assert len(cards) == 3 and cards[0]["new"] and cards[0]["word"] == "禁止"
    assert "<ruby>" in cards[0]["example_html"] and "audio" not in cards[0]
    assert cards[0]["trad"] == ""                          # traditional forms are shown from Unit 8
    assert "3 new words" in signed_in.get("/dashboard").data.decode()

    r = signed_in.post("/review/grade", json={"word": "禁止", "grade": "good"}).get_json()
    assert r["interval"] == 1 and r["due"] == (date.today() + timedelta(days=1)).isoformat()
    r = signed_in.post("/review/grade", json={"word": "遵守", "grade": "again"}).get_json()
    assert r["again"] is True

    # 遵守 is due again today; the daily limit on new words still counts both.
    cards = signed_in.get("/review/cards").get_json()["cards"]
    words = [c["word"] for c in cards]
    assert words[0] == "遵守" and "禁止" not in words and len(cards) == 1 + 3 - 2

    assert signed_in.post("/review/grade", json={"word": "遵守", "grade": "maybe"}).status_code == 400
    assert signed_in.post("/review/grade", json={"word": "不存在", "grade": "good"}).status_code == 404
    with app.app_context():
        assert WordReview.query.count() == 2
    assert signed_in.get("/review?unit=1").status_code == 200
    assert len(signed_in.get("/review/cards?unit=1").get_json()["cards"]) == len(cards)


def test_daily_limit_message(signed_in, monkeypatch):
    monkeypatch.setattr(srs, "NEW_PER_DAY", 2)
    signed_in.get("/unit/1/intro")
    for c in signed_in.get("/review/cards").get_json()["cards"]:
        signed_in.post("/review/grade", json={"word": c["word"], "grade": "good"})
    data = signed_in.get("/review/cards").get_json()
    assert data["cards"] == [] and "today's 2 new words" in data["message"]
