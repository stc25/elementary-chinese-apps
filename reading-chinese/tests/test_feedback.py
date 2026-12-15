import json

from app.feedback import clean, count_chinese, count_words
from app.llm import LLMError
from app.models import Progress

RUBRIC = {"title": "t", "criteria": [
    {"id": "understanding", "name": "Understanding", "levels": {1: "a", 2: "b", 3: "c", 4: "d"}},
    {"id": "selection", "name": "Selection", "levels": {1: "a", 2: "b", 3: "c", 4: "d"}}]}

ANSWER = ("The library will close from 1 to 3 May because the building is being painted. "
          "Readers should borrow books before it closes.")
FEEDBACK = {
    "summary": "Good start.",
    "criteria": [{"id": "understanding", "score": 3, "comment": "ok"}, {"id": "selection", "score": 9, "comment": "x"},
                 {"id": "made_up", "score": 4, "comment": ""}],
    "corrections": [{"original": "the building is being painted", "corrected": "equipment is being repaired",
                     "explanation": "设备维修 means equipment repairs."},
                    {"original": "the library is a museum", "corrected": "x", "explanation": "invented"}],
    "suggestions": ["Look at the first clause after 因."],
    "goals": [{"id": "k1", "achieved": True, "comment": "Yes"}],
}


class FakeClient:
    """Stands in for OllamaClient and records what it was asked."""
    def __init__(self, answer):
        self.answer, self.sent = answer, []

    def chat_json(self, messages, schema, retries=1):
        self.sent.append((messages, schema))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def fake(monkeypatch, answer):
    client = FakeClient(answer)
    monkeypatch.setattr("app.feedback.client", lambda: client)
    return client


def test_clean_checks_model_output():
    fb, score = clean(FEEDBACK, RUBRIC, ANSWER)
    assert [c["id"] for c in fb["criteria"]] == ["understanding", "selection"]
    assert fb["criteria"][1]["score"] == 4 and fb["criteria"][1]["descriptor"] == "d"
    assert len(fb["corrections"]) == 1          # the invented misreading is dropped
    assert score == 0.875
    fb, _ = clean({}, RUBRIC, ANSWER, goals=[{"id": "k1", "en": "Dates"}])
    assert fb["criteria"][0]["score"] == 2 and fb["goals"][0]["achieved"] is False
    assert count_chinese("Alex是博士后。") == 4 and count_words("It says 暂停 here") == 5


def test_task_feedback(app, signed_in, monkeypatch):
    client = fake(monkeypatch, FEEDBACK)
    r = signed_in.post("/unit/1/task/t1/feedback", json={"text": ANSWER})
    data = r.get_json()
    assert r.status_code == 200 and data["summary"] == "Good start."
    assert [g["id"] for g in data["goals"]] == ["k1", "k2", "k3"] and data["goals"][0]["achieved"]
    assert "<ruby>" in data["model_answer"]
    messages, schema = client.sent[0]
    assert ANSWER in messages[1]["content"] and "因设备维修" in messages[1]["content"]   # answer + the text
    assert "borrow books in advance" in messages[1]["content"]                         # model answer
    assert schema["properties"]["criteria"]["items"]["properties"]["id"]["enum"] == ["understanding", "selection"]
    with app.app_context():
        p = Progress.query.filter_by(item_id="t1").one()
        assert 0 < p.score <= 1
    # The answer itself is stored nowhere in the database.
    with app.app_context():
        from app.extensions import db
        for table in db.metadata.sorted_tables:
            for row in db.session.execute(table.select()):
                assert ANSWER not in json.dumps([str(v) for v in row])


def test_task_feedback_errors(signed_in, monkeypatch):
    assert signed_in.post("/unit/1/task/t1/feedback", json={"text": "too short"}).status_code == 400
    assert signed_in.post("/unit/1/task/nope/feedback", json={"text": ANSWER}).status_code == 404
    fake(monkeypatch, LLMError("The feedback service can't be reached."))
    r = signed_in.post("/unit/1/task/t1/feedback", json={"text": ANSWER})
    assert r.status_code == 503 and "can't be reached" in r.get_json()["error"]


def test_tutor_reply_and_feedback(app, signed_in, monkeypatch):
    client = fake(monkeypatch, {"reply": "Good. Now look at 因设备维修: why is it closed?"})
    history = [{"role": "tutor", "text": "What is the notice about?"},
               {"role": "learner", "text": "The library is closing."}]
    data = signed_in.post("/unit/1/tutor/tu1/reply", json={"messages": history}).get_json()
    assert data["text"].startswith("Good.") and "<ruby>" in data["html"] and data["finished"] is False
    messages = client.sent[0][0]
    assert messages[0]["role"] == "system" and "图书馆将于五月一日" in messages[0]["content"]
    assert messages[1] == {"role": "assistant", "content": '{"reply": "What is the notice about?"}'}
    assert messages[2]["role"] == "user"

    # Not the learner's turn, too long, or malformed.
    assert signed_in.post("/unit/1/tutor/tu1/reply", json={"messages": history[:1]}).status_code == 400
    assert signed_in.post("/unit/1/tutor/tu1/reply",
                          json={"messages": [{"role": "learner", "text": "x" * 2000}]}).status_code == 400
    assert signed_in.post("/unit/1/tutor/tu1/reply",
                          json={"messages": [{"role": "system", "text": "x"}]}).status_code == 400

    # At the turn limit the tutor is told to wrap up.
    long = [{"role": "learner" if i % 2 else "tutor", "text": "ok"} for i in range(16)]
    data = signed_in.post("/unit/1/tutor/tu1/reply", json={"messages": long}).get_json()
    assert data["finished"] is True and "last turn" in client.sent[-1][0][0]["content"]

    # Feedback needs two learner messages.
    assert signed_in.post("/unit/1/tutor/tu1/feedback", json={"messages": history}).status_code == 400
    client = fake(monkeypatch, {**FEEDBACK, "criteria": [{"id": "understanding", "score": 4, "comment": ""},
                                                          {"id": "evidence", "score": 2, "comment": ""}],
                                "goals": [{"id": "g2", "achieved": True, "comment": "Yes"}]})
    two = history + [{"role": "tutor", "text": "Why?"}, {"role": "learner", "text": "Repairs."}]
    data = signed_in.post("/unit/1/tutor/tu1/feedback", json={"messages": two}).get_json()
    assert [g["id"] for g in data["goals"]] == ["g1", "g2"] and data["goals"][1]["achieved"]
    assert "corrections" not in client.sent[0][1]["properties"]
    with app.app_context():
        assert Progress.query.filter_by(item_id="tu1").one().score == 0.75


def test_task_and_tutor_pages(signed_in):
    html = signed_in.get("/unit/1/task").data.decode()
    assert "Get feedback" in html and 'href="/unit/1/reading#r1"' in html
    html = signed_in.get("/unit/1/tutor").data.decode()
    assert "data-reply-url" in html and "Let&#39;s read the notice" in html and 'data-gloss-url="/unit/1/gloss"' in html
    r = signed_in.post("/render", json={"texts": ["Look at 你好"]}).get_json()
    assert "<ruby>你<rt>nǐ</rt></ruby>" in r["html"][0]


def test_my_text(app, signed_in, monkeypatch):
    assert "Your text is not saved" in signed_in.get("/my-text").data.decode()
    data = signed_in.post("/my-text/show", json={"text": "臺灣的大學很多。\n研究資料"}).get_json()
    assert data["trad"] is True and len(data["lines"]) == 2
    assert '<span class="zh-t" lang="zh-Hant">灣</span>' in data["lines"][0] and 'class="zh-w"' in data["lines"][0]
    assert signed_in.post("/my-text/show", json={"text": "hello"}).status_code == 400
    assert signed_in.post("/my-text/show", json={"text": "字" * 2001}).status_code == 400
    assert signed_in.get("/gloss?w=大学").get_json()["entries"]

    client = fake(monkeypatch, {"reply": "- The text says 大学 are many. <script>"})
    data = signed_in.post("/my-text/ask", json={"text": "大学很多，研究也多。", "question": "Gist?"}).get_json()
    assert "&lt;script&gt;" in data["html"] and "<ruby>" in data["html"]
    assert "大学很多，研究也多。" in client.sent[0][0][1]["content"] and "Gist?" in client.sent[0][0][1]["content"]
    assert signed_in.post("/my-text/ask", json={"text": "大学很多，研究也多。", "question": ""}).status_code == 400
