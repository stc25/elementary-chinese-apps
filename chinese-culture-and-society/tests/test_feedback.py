import json

from app.feedback import clean, count_chinese
from app.llm import LLMError
from app.models import Progress

RUBRIC = {"title": "t", "criteria": [
    {"id": "task", "name": "Task", "levels": {1: "a", 2: "b", 3: "c", 4: "d"}},
    {"id": "accuracy", "name": "Accuracy", "levels": {1: "a", 2: "b", 3: "c", 4: "d"}}]}

TEXT = "尊敬的陈教授：您好！谢谢您的好消息！我很感兴趣城市规划。我下周二有时间。期待您的回复！"
FEEDBACK = {
    "summary": "Good start.",
    "criteria": [{"id": "task", "score": 3, "comment": "ok"}, {"id": "accuracy", "score": 9, "comment": "x"},
                 {"id": "made_up", "score": 4, "comment": ""}],
    "corrections": [{"original": "我很感兴趣城市规划。", "corrected": "我对城市规划很感兴趣。", "explanation": "对…感兴趣"},
                    {"original": "我是学生", "corrected": "我是博士后", "explanation": "invented"}],
    "suggestions": ["Use 作为."],
    "goals": [{"id": "g1", "achieved": True, "comment": "Yes"}],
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
    fb, score = clean(FEEDBACK, RUBRIC, TEXT)
    assert [c["id"] for c in fb["criteria"]] == ["task", "accuracy"]
    assert fb["criteria"][1]["score"] == 4 and fb["criteria"][1]["descriptor"] == "d"
    assert len(fb["corrections"]) == 1          # the invented correction is dropped
    assert score == 0.875
    fb, _ = clean({}, RUBRIC, TEXT, goals=[{"id": "g1", "en": "Say hello"}])
    assert fb["criteria"][0]["score"] == 2 and fb["goals"][0]["achieved"] is False
    assert count_chinese("Alex是博士后。") == 4


def test_writing_feedback(app, signed_in, monkeypatch):
    client = fake(monkeypatch, FEEDBACK)
    r = signed_in.post("/unit/1/writing/w1/feedback", json={"text": TEXT})
    data = r.get_json()
    assert r.status_code == 200 and data["summary"] == "Good start."
    assert data["model_answer"] and "<ruby>" in data["model_answer"][0]
    messages, schema = client.sent[0]
    assert TEXT in messages[1]["content"] and "此致" in messages[1]["content"]   # task + model answer
    assert schema["properties"]["criteria"]["items"]["properties"]["id"]["enum"] == \
        ["task", "range", "accuracy", "register"]
    with app.app_context():
        p = Progress.query.filter_by(item_id="w1").one()
        assert 0 < p.score <= 1
    # The text itself is stored nowhere in the database.
    with app.app_context():
        from app.extensions import db
        for table in db.metadata.sorted_tables:
            for row in db.session.execute(table.select()):
                assert TEXT not in json.dumps([str(v) for v in row])


def test_writing_feedback_errors(signed_in, monkeypatch):
    assert signed_in.post("/unit/1/writing/w1/feedback", json={"text": "hello"}).status_code == 400
    assert signed_in.post("/unit/1/writing/nope/feedback", json={"text": TEXT}).status_code == 404
    fake(monkeypatch, LLMError("The feedback service can't be reached."))
    r = signed_in.post("/unit/1/writing/w1/feedback", json={"text": TEXT})
    assert r.status_code == 503 and "can't be reached" in r.get_json()["error"]


def test_chat_reply_and_feedback(app, signed_in, monkeypatch):
    client = fake(monkeypatch, {"reply": "我研究老人怎么使用公共空间。"})
    history = [{"role": "character", "text": "你好，Alex！"}, {"role": "learner", "text": "你好！你的研究方向是什么？"}]
    data = signed_in.post("/unit/1/chat/c1/reply", json={"messages": history}).get_json()
    assert data["text"].startswith("我研究") and "<ruby>" in data["html"] and data["finished"] is False
    messages = client.sent[0][0]
    assert messages[0]["role"] == "system" and "林晓" in messages[0]["content"]
    assert messages[1] == {"role": "assistant", "content": '{"reply": "你好，Alex！"}'}
    assert messages[2]["role"] == "user"

    # Not the learner's turn, too long, or malformed.
    assert signed_in.post("/unit/1/chat/c1/reply", json={"messages": history[:1]}).status_code == 400
    assert signed_in.post("/unit/1/chat/c1/reply",
                          json={"messages": [{"role": "learner", "text": "长" * 400}]}).status_code == 400
    assert signed_in.post("/unit/1/chat/c1/reply", json={"messages": [{"role": "system", "text": "x"}]}).status_code == 400

    # At the turn limit the character is told to wrap up.
    long = [{"role": "learner" if i % 2 else "character", "text": "好的"} for i in range(24)]
    data = signed_in.post("/unit/1/chat/c1/reply", json={"messages": long}).get_json()
    assert data["finished"] is True and "last turn" in client.sent[-1][0][0]["content"]

    # Feedback needs two learner messages.
    assert signed_in.post("/unit/1/chat/c1/feedback", json={"messages": history}).status_code == 400
    fake(monkeypatch, FEEDBACK)
    two = history + [{"role": "character", "text": "老人。"}, {"role": "learner", "text": "我很感兴趣城市规划。"}]
    data = signed_in.post("/unit/1/chat/c1/feedback", json={"messages": two}).get_json()
    assert [g["id"] for g in data["goals"]] == ["g1", "g2", "g3", "g4"] and data["goals"][0]["achieved"]
    assert len(data["corrections"]) == 1
    with app.app_context():
        assert Progress.query.filter_by(item_id="c1").one().score > 0


def test_writing_and_chat_pages(signed_in):
    assert "Get feedback" in signed_in.get("/unit/1/writing").data.decode()
    html = signed_in.get("/unit/1/chat").data.decode()
    assert "终于在网上见面了" in html and "data-reply-url" in html
    r = signed_in.post("/pinyin", json={"texts": ["你好"]}).get_json()
    assert "<ruby>你<rt>nǐ</rt></ruby>" in r["html"][0]
