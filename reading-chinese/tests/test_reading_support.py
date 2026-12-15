"""Traditional characters and tap-to-gloss."""
from app.content import is_traditional, ruby, script, segment, simplified, traditional
from app.dictionary import lookup, readable, tone_marks


def test_traditional_uses_taiwan_standard(app):
    with app.app_context():
        assert traditional("头发和发展") == "頭髮和發展"
        assert traditional("为什么在这里吃面条") == "為什麼在這裡吃麵條"
        assert len(traditional("老旧小区改造")) == len("老旧小区改造")


def test_traditional_corrections_from_content(app, tmp_path):
    (tmp_path / "traditional.yaml").write_text("phrases: {面条: 麪條}\n", encoding="utf-8")
    app.config["CONTENT_DIR"] = tmp_path
    with app.app_context():
        assert traditional("吃面条") == "吃麪條"


def test_script_and_ruby_carry_both_forms(app):
    with app.app_context():
        assert str(script("学院")) == '<span class="zh-s">学院</span><span class="zh-t" lang="zh-Hant">學院</span>'
        assert str(script("中文")) == "中文"            # the same in both scripts: no extra markup
        assert '<ruby><span class="zh-s">学</span><span class="zh-t" lang="zh-Hant">學</span><rt>xué</rt></ruby>' in str(ruby("学"))


def test_texts_written_in_traditional(app):
    with app.app_context():
        assert simplified("臺灣軟體") == "台湾软体"          # character by character: the vocabulary is kept
        assert is_traditional("資訊") and not is_traditional("资讯")
        assert str(script("資訊", trad=True)) == '<span class="zh-s">资讯</span><span class="zh-t" lang="zh-Hant">資訊</span>'
        html = str(ruby("頭髮", trad=True))
        assert '<span class="zh-s">发</span><span class="zh-t" lang="zh-Hant">髮</span><rt>fà</rt>' in html


def test_segment_prefers_unit_words_then_dictionary(app):
    with app.app_context():
        assert segment("我们应该保护环境") == ["我们", "应该", "保护", "环境"]
        assert segment("居民参与很重要", {"居民参与"}) == ["居民参与", "很", "重要"]
        html = str(ruby("保护环境", words=True))
        assert html.count('class="zh-w"') == 2 and 'data-w="保护"' in html


def test_dictionary_lookup_and_tone_marks():
    assert tone_marks("fa1 zhan3") == "fāzhǎn" and tone_marks("lu:4 se4") == "lǜsè"
    assert tone_marks("Bei3 jing1") == "Běijīng" and tone_marks("liu2") == "liú"
    entries = lookup("发展")
    assert entries[0]["pinyin"] == "fāzhǎn" and "to develop" in entries[0]["meanings"]
    assert lookup("没有这个词语哦") == []
    assert readable("CL:所[suo3]") == "measure word: 所[suǒ]"
    assert readable("favorite of Su Shi 蘇軾|苏轼") == "favorite of Su Shi 苏轼"


def test_reading_text_words_can_be_tapped(signed_in):
    html = signed_in.get("/unit/1/reading").data.decode()
    assert 'data-gloss-url="/unit/1/gloss"' in html
    assert 'data-w="敬请谅解"' in html          # a gloss from the unit stays one word
    assert "data-script-select" in html and "CC-CEDICT" in html


def test_gloss_gives_unit_meaning_first(signed_in):
    data = signed_in.get("/unit/1/gloss?w=维修").get_json()
    assert data["trad"] == "維修"
    assert data["entries"][0] == {"pinyin": "wéixiū", "meanings": ["to repair; to maintain"],
                                  "source": "Core word in this unit"}
    assert any(e["source"] == "CC-CEDICT" for e in data["entries"][1:])
    data = signed_in.get("/unit/1/gloss?w=夜市").get_json()       # a gloss in a traditional text
    assert data["entries"][0]["source"] == "Explained in this unit"
    assert len(data["entries"]) == 1                              # CC-CEDICT says the same: not repeated


def test_gloss_falls_back_to_dictionary_and_checks_input(signed_in, client):
    data = signed_in.get("/unit/1/gloss?w=合作").get_json()
    assert data["entries"] and all(e["source"] == "CC-CEDICT" for e in data["entries"])
    assert signed_in.get("/unit/1/gloss?w=abc").status_code == 400
    assert signed_in.get("/unit/1/gloss").status_code == 400
    assert signed_in.get("/unit/99/gloss?w=合作").status_code == 404
