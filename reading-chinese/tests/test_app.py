import re

import pytest
from pathlib import Path

from app.content import mixed, ruby
from app.llm import LLMError, OllamaClient
from conftest import register

APP_DIR = Path(__file__).resolve().parent.parent / "app"


# --- Accounts --------------------------------------------------------------------------------

def test_pages_need_sign_in(client):
    r = client.get("/dashboard")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_root_shows_sign_in_without_redirecting(client):
    r = client.get("/")
    assert r.status_code == 200 and "Sign in" in r.get_data(as_text=True)


def test_register_and_sign_in(client):
    r = register(client)
    assert b"Welcome, Alex" in r.data
    client.post("/logout", follow_redirects=True)
    r = client.post("/login", data={"email": "ALEX@example.org", "password": "correct horse battery"},
                    follow_redirects=True)
    assert b"Welcome, Alex" in r.data


def test_wrong_password(client):
    register(client)
    client.post("/logout")
    r = client.post("/login", data={"email": "alex@example.org", "password": "nope"}, follow_redirects=True)
    assert b"not correct" in r.data


def test_short_password_and_duplicate_email(client):
    r = register(client, password="short")
    assert b"at least 10 characters" in r.data
    register(client)
    client.post("/logout")
    r = register(client)
    assert b"already an account" in r.data


def test_login_ignores_offsite_next(client):
    register(client)
    client.post("/logout")
    r = client.post("/login?next=https://evil.example/", data={"email": "alex@example.org",
                                                               "password": "correct horse battery"})
    assert r.headers["Location"].endswith("/dashboard")


@pytest.mark.parametrize("target", ["//evil.example", "///evil.example", "/\\evil.example", "/\\/evil.example",
                                    "\\\\evil.example", "/\t/evil.example", "/\n/evil.example",
                                    "/ /evil.example", "http:evil.example", "javascript:alert(1)"])
def test_login_refuses_every_offsite_next_trick(client, target):
    register(client)
    client.post("/logout")
    r = client.post("/login", query_string={"next": target}, data={"email": "alex@example.org",
                                                                      "password": "correct horse battery"})
    assert r.headers["Location"].endswith("/dashboard")


def test_login_follows_an_onsite_next(client):
    register(client)
    client.post("/logout")
    r = client.post("/login?next=/dashboard%3Fx=1", data={"email": "alex@example.org",
                                                          "password": "correct horse battery"})
    assert r.headers["Location"].endswith("/dashboard?x=1")


# --- Pages -----------------------------------------------------------------------------------

def test_dashboard_lists_units(signed_in):
    r = signed_in.get("/dashboard")
    html = r.data.decode()
    assert "公共文字" in html and "回顾" in html
    assert 'src="/static/img/hero/landing.jpg"' in html and 'class="hero hero--landing" src="/static/img/hero/landing.jpg"' in html
    assert 'href="/unit/1"' in html and 'href="/unit/16"' in html
    assert html.count('unit-card__number">Unit 16<') == 1
    assert "Reading Chinese" in html and 'href="/my-text"' in html


def test_unit_and_overview(signed_in):
    html = signed_in.get("/unit/1").data.decode()
    assert "In this unit" in html and 'src="/static/img/hero/unit01.jpg"' in html
    assert "Extensive reading" in html and "English task" in html and "Listening" not in html
    html = signed_in.get("/unit/1/intro").data.decode()
    assert "Questions to keep in mind" in html and "Reading skill" in html
    assert '<ruby><span class="zh-s">公</span><span class="zh-t" lang="zh-Hant">公</span>' not in html
    assert signed_in.get("/unit/17").status_code == 404


def test_removed_parts_are_gone(signed_in):
    for part in ("listening", "grammar", "classical", "writing", "chat", "background", "audio/l1.mp3"):
        assert signed_in.get(f"/unit/1/{part}").status_code == 404, part


def test_pinyin_off_by_default(signed_in):
    html = signed_in.get("/unit/1/reading").data.decode()
    assert '<html lang="en" class="pinyin-off">' in html and "Pinyin: off" in html
    assert '<ruby><span class="zh-s">书</span><span class="zh-t" lang="zh-Hant">書</span><rt>shū</rt></ruby>' in html


def test_reading_page(signed_in):
    html = signed_in.get("/unit/1/reading").data.decode()
    assert "Before reading" in html and 'id="ex-r1-pre-prompt"' in html
    assert 'data-type="select_word"' in html and "zh-text__heading" in html
    assert '<span class="speaker">' in html                       # a line with `who`
    assert signed_in.post("/unit/1/check/r1-q3", json={"response": {"choice": 4}}).get_json()["correct"]


def test_vocab_page(signed_in):
    html = signed_in.get("/unit/1/vocab").data.decode()
    assert "Theme words" in html and "Word building" in html and "public notice" in html
    assert "data-play" not in html                                 # no audio in this course
    assert signed_in.post("/unit/1/check/wb-q1", json={"response": {"choice": 0}}).get_json()["correct"]


def test_traditional_text(signed_in):
    html = signed_in.get("/unit/1/extensive").data.decode()
    assert 'class="unit-section as-trad"' in html and "in traditional characters" in html
    # Written in traditional characters: both forms in the page, pinyin from the simplified form.
    assert '<ruby><span class="zh-s">湾</span><span class="zh-t" lang="zh-Hant">灣</span><rt>wān</rt></ruby>' in html
    assert 'data-w="夜市"' in html and 'data-timer' in html
    assert "data-script-select" in html


def test_reading_speed(app, signed_in):
    url = "/unit/1/speed/e1"
    data = signed_in.post(url, json={"seconds": 12}).get_json()
    assert data["chars"] == 22 and data["cpm"] == round(22 * 60 / 12)
    signed_in.post(url, json={"seconds": 30})
    from app.models import ReadingSpeed
    with app.app_context():
        assert ReadingSpeed.query.one().seconds == 30            # the latest time is kept
    assert signed_in.post(url, json={"seconds": 2}).status_code == 400
    assert signed_in.post(url, json={"seconds": "fast"}).status_code == 400
    assert signed_in.post("/unit/1/speed/r1", json={"seconds": 30}).status_code == 404
    assert "characters a minute" in signed_in.get("/unit/1/extensive").data.decode()


def test_own_cookies(app, client):
    assert app.config["SESSION_COOKIE_NAME"] == "rc_session"
    register(client)
    assert client.get_cookie("rc_session") is not None


def test_assessment_unit_parts(signed_in):
    html = signed_in.get("/unit/16").data.decode()
    assert "About this assessment" in html and "Your profile" in html and "Can-do review" in html
    assert "Vocabulary" not in html and "Overview" not in html
    for part in ("intro", "vocab", "skill", "language", "tutor"):
        assert signed_in.get(f"/unit/16/{part}").status_code == 404
    assert signed_in.get("/unit/1/profile").status_code == 404
    html = signed_in.get("/unit/16/profile").data.decode()
    assert "not tried yet" in html and "Try the reading tasks" in html


def test_assessment_profile(signed_in):
    signed_in.post("/unit/16/check/r1-q1", json={"response": {"choice": "true"}})   # right
    signed_in.post("/unit/16/check/r1-q2", json={"response": {"choice": 0}})        # wrong (六51)
    signed_in.post("/unit/16/check/e1-q1", json={"response": {"choice": "true"}})   # right, traditional
    signed_in.post("/unit/16/speed/e1", json={"seconds": 15})
    signed_in.post("/unit/16/self-check", data={"rating-ca1": "2"})
    html = signed_in.get("/unit/16/profile").data.decode()
    assert "Reading for gist" in html and "Traditional characters" in html and "Sentence structure" not in html
    assert html.count("Revise this unit") == 1                    # unit 1: 2 of 3 right
    assert 'href="/unit/1/language#g-六51"' in html               # language point to revise
    assert "2 · With a lot of help" in html and "characters a minute" in html


def test_security_headers(signed_in):
    csp = signed_in.get("/dashboard").headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "style-src 'self'" in csp


def test_templates_have_no_inline_code():
    for path in APP_DIR.glob("templates/**/*.html"):
        html = path.read_text(encoding="utf-8")
        assert "style=" not in html, f"inline style in {path.name}"
        assert "<style" not in html, f"<style> block in {path.name}"
        assert not re.search(r"<script(?![^>]*\bsrc=)", html), f"inline <script> in {path.name}"
        assert not re.search(r"\son[a-z]+=", html), f"inline event handler in {path.name}"


# --- Pinyin ----------------------------------------------------------------------------------

def test_ruby():
    html = str(ruby("Alex去杭州"))
    assert html.startswith('<span lang="zh-Hans"><ruby>Alex<rt></rt></ruby><ruby>去<rt>qù</rt></ruby>')
    assert "<ruby>杭<rt>háng</rt></ruby>" in html
    assert "<ruby>得<rt>děi</rt></ruby>" in str(ruby("我得走了", {"得": "děi"}))
    assert "&lt;" in str(ruby("<b>你</b>")) and "<b>" not in str(ruby("<b>你</b>"))
    assert "<ruby>Alex Morgan<rt></rt></ruby>" in str(ruby("我是Alex Morgan。"))


def test_mixed_escapes_and_adds_pinyin():
    html = str(mixed("Look at 暂停 <b>here</b>.\nNext"))
    assert "&lt;b&gt;" in html and "<b>" not in html and "<br>" in html
    assert "<ruby>" in html and "<rt>zàn</rt>" in html


def test_rich_renders_tables():
    from app.content import rich
    html = str(rich("| Formula | Meaning |\n|---|---|\n| 「请勿」 | please do not |"))
    assert "<table>" in html and "<rt>wù</rt>" in html


def test_figures_in_texts(signed_in):
    html = signed_in.get("/unit/1/reading").data.decode()
    assert html.count('<figure class="chart') == 2
    assert 'class="chart__svg"' in html and 'role="img"' in html
    assert "<title>2026年：150.5人</title>" in html                 # tooltip on every bar
    assert '<details class="chart__data">' in html                  # the figures as a table
    assert 'class="chart__table"' in html and "<rt>xīng</rt>" in html  # table cells have pinyin
    assert "style=" not in html


def test_figure_helpers():
    from app import figures
    from app.charts import nice_ticks
    assert nice_ticks(10.3) == [0, 5, 10, 15]
    assert nice_ticks(58) == [0, 20, 40, 60]
    fig = {"type": "bar", "title": "图", "unit": "万人", "x": ["2025年"], "values": [9.0], "source": "统计局"}
    assert figures.plain_lines(fig) == ["图", "单位：万人", "2025年：9.0", "资料来源：统计局"]
    assert figures.problems(fig) == []
    assert figures.problems({**fig, "values": [1, 2]})               # values and labels differ
    assert figures.problems({"type": "parts", "title": "图", "parts": [["一", 50], ["二", 40]]})
    assert figures.problems({"type": "pie", "title": "图"})


def test_text_plain_and_count_include_figures(app):
    from app import content
    text = {"lines": [{"zh": "你好。"}, {"figure": {"type": "table", "title": "表一", "columns": ["城市"], "rows": [["杭州"]]}}]}
    with app.app_context():
        assert content.text_plain(text) == "你好。\n表一\n城市\n杭州"
        assert content.count_chars(text) == 8


def test_ruby_keeps_punctuation_with_characters():
    html = str(ruby("我……他说：“好。”"))
    # Closing marks stay with the character before them, opening marks with the one after.
    assert '<span class="zh-nb"><ruby>我<rt>wǒ</rt></ruby><ruby>…<rt></rt></ruby><ruby>…<rt></rt></ruby></span>' in html
    assert ('<span class="zh-nb"><ruby><span class="zh-s">说</span><span class="zh-t" lang="zh-Hant">說</span><rt>shuō</rt></ruby><ruby>：<rt></rt></ruby></span>'
            '<span class="zh-nb"><ruby>“<rt></rt></ruby><ruby>好<rt>hǎo</rt></ruby><ruby>。<rt></rt></ruby>'
            '<ruby>”<rt></rt></ruby></span>') in html
    assert html.count('class="zh-nb"') == 3
    assert 'zh-nb' not in str(ruby("我是 Alex"))


# --- LLM client ------------------------------------------------------------------------------

class FakeResponse:
    def __init__(self, status, content):
        self.status_code, self._content = status, content

    def json(self):
        return {"message": {"content": self._content}}


def test_llm_json(monkeypatch):
    sent = {}

    def fake_post(url, json, headers, timeout):
        sent.update(url=url, body=json, headers=headers)
        return FakeResponse(200, '{"reply": "你好"}')

    monkeypatch.setattr("app.llm.requests.post", fake_post)
    client = OllamaClient("https://ollama.com/", "qwen", api_key="k")
    assert client.chat_json([{"role": "user", "content": "hi"}], {"type": "object"}) == {"reply": "你好"}
    assert sent["url"] == "https://ollama.com/api/chat"
    assert sent["headers"] == {"Authorization": "Bearer k"}
    assert sent["body"]["format"] == {"type": "object"} and sent["body"]["stream"] is False
    # Ollama Cloud ignores `format`, so the schema is also stated in the system message.
    assert sent["body"]["messages"][0]["role"] == "system" and "JSON schema" in sent["body"]["messages"][0]["content"]


def test_llm_json_in_prose_or_fence(monkeypatch):
    replies = iter(['Here you are:\n```json\n{"reply": "好"}\n```', "no json at all", "still none"])
    monkeypatch.setattr("app.llm.requests.post", lambda *a, **k: FakeResponse(200, next(replies)))
    client = OllamaClient("https://ollama.com", "m")
    system = [{"role": "system", "content": "Be kind."}, {"role": "user", "content": "hi"}]
    assert client.chat_json(system, {"type": "object"}) == {"reply": "好"}
    assert system[0]["content"] == "Be kind."          # the caller's messages are not changed
    with pytest.raises(LLMError):
        client.chat_json(system, {"type": "object"})   # two unreadable replies in a row


def test_llm_errors(monkeypatch):
    monkeypatch.setattr("app.llm.requests.post", lambda *a, **k: FakeResponse(200, "not json"))
    client = OllamaClient("http://localhost:11434", "qwen")
    try:
        client.chat_json([], {})
        assert False, "expected LLMError"
    except LLMError:
        pass
    monkeypatch.setattr("app.llm.requests.post", lambda *a, **k: FakeResponse(500, ""))
    try:
        client.chat([])
        assert False, "expected LLMError"
    except LLMError as exc:
        assert "500" in str(exc)


def test_pinyin_corrections(app):
    with app.app_context():
        assert "<ruby>差<rt>chā</rt></ruby>" in str(ruby("七个小时的时差"))
        assert "<ruby>得<rt>děi</rt></ruby>" in str(ruby("我们得抓紧。"))


def test_particle_de(app):
    def readings(text):
        return re.findall(r"<rt>(.*?)</rt>", str(ruby(text)))
    with app.app_context():
        assert readings("布置得很舒适")[2] == "de"
        assert readings("放得下")[1] == "de"
        assert readings("买得到")[1] == "de"
        assert readings("我们得到了")[2] == "dé"
        assert readings("获得了资助")[1] == "dé"


def test_ling_has_pinyin(app):
    with app.app_context():
        assert "<ruby>〇<rt>líng</rt></ruby>" in str(ruby("二〇一二年"))


def test_erhua(app):
    def readings(text):
        return re.findall(r"<rt>(.*?)</rt>", str(ruby(text)))
    with app.app_context():
        assert readings("你在哪儿")[-1] == "r"
        assert readings("有点儿咸")[2] == "r"
        assert readings("他的女儿")[-1] == "ér"
        assert readings("周大爷的儿子")[4] == "ér"
        assert readings("儿女")[0] == "ér"


def test_particle_di(app):
    def readings(text):
        return re.findall(r"<rt>(.*?)</rt>", str(ruby(text)))
    with app.app_context():
        assert readings("船慢慢地开过来")[3] == "de"
        assert readings("大家认真地听")[4] == "de"
        assert readings("坐在地上")[2] == "dì"
        assert readings("当地居民")[1] == "dì"
        assert readings("别的地方")[2] == "dì"
        assert readings("这块地很大")[2] == "dì"
        assert readings("世界各地")[3] == "dì"


def test_gap_parts_keep_punctuation_with_gap():
    from app.exercises import gap_parts
    assert gap_parts("她说：“{1}！”我{2}，你") == [
        ("text", "她说：", "", ""), ("gap", "1", "“", "！”"),
        ("text", "我", "", ""), ("gap", "2", "", "，"), ("text", "你", "", "")]


def test_csrf_tokens_do_not_expire_and_stale_ones_get_json(signed_in, app):
    """A page left open keeps working; a token from another session gets a JSON reply that tells
    static/js/main.js (postJSON) to fetch a fresh token from /csrf-token and try again."""
    assert app.config["WTF_CSRF_TIME_LIMIT"] is None
    app.config["WTF_CSRF_ENABLED"] = True
    body = {"response": {"choice": 0}}
    r = signed_in.post("/unit/1/check/r1-pre", json=body, headers={"X-CSRFToken": "stale"})
    assert r.status_code == 400 and r.get_json()["csrf"] is True
    token = signed_in.get("/csrf-token").get_json()["token"]
    r = signed_in.post("/unit/1/check/r1-pre", json=body, headers={"X-CSRFToken": token})
    assert r.status_code == 200 and "score" in r.get_json()
