"""Read course content from the YAML files in content/. Files are re-read when they change on disk,
so content edits show up without restarting the app."""

import html
import re
from pathlib import Path

import markdown as md
import yaml
from flask import current_app
from markupsafe import Markup, escape
from pypinyin import Style, load_phrases_dict, pinyin
from pypinyin.seg.mmseg import seg

SECTIONS = ["unit", "vocab", "reading", "listening", "grammar",
            "writing", "chat", "culture", "selfcheck"]
_cache = {}  # path -> (mtime, data)


def _load(path: Path):
    mtime = path.stat().st_mtime
    cached = _cache.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    _cache[path] = (mtime, data)
    return data


def content_dir():
    return current_app.config["CONTENT_DIR"]


def unit_dir(n):
    return content_dir() / "units" / f"unit{n:02d}"


def list_units():
    """All units in the syllabus, each with `available` = True if its content has been written."""
    units = []
    for u in _load(content_dir() / "syllabus.yaml")["units"]:
        n = u["unit"]
        units.append({"unit": n, "title_zh": u["title_zh"], "title_en": u["title_en"],
                      "available": (unit_dir(n) / "unit.yaml").exists()})
    return units


def load_unit(n):
    """Every section of unit n as a dict keyed by section name, or None if it isn't written yet."""
    d = unit_dir(n)
    if not (d / "unit.yaml").exists():
        return None
    return {s: _load(d / f"{s}.yaml") for s in SECTIONS if (d / f"{s}.yaml").exists()}


def is_assessment(unit):
    """True for the formative assessment unit (no vocabulary, grammar or culture of its own)."""
    return bool(unit["unit"].get("assessment"))


def grammar_points():
    """{HSK code or beyond-text: (unit number, English title)} for grammar taught in written units."""
    found = {}
    for u in list_units():
        if not u["available"]:
            continue
        for p in (load_unit(u["unit"]).get("grammar") or {}).get("points", []):
            key = p.get("code") or p.get("beyond")
            found.setdefault(key, (u["unit"], p["title"]["en"]))
    return found


def cast():
    return _load(content_dir() / "cast.yaml")["characters"]


def rubrics():
    return _load(content_dir() / "rubrics.yaml")["rubrics"]


def unit_words(unit):
    """The unit's new words, for the role-play character to draw on."""
    return [w["word"] for s in unit.get("vocab", {}).get("sets", []) for w in s.get("words", [])]


def part_item_ids(unit):
    """Ids of everything that counts towards progress, by unit part (story, vocab, …)."""
    ids = {"story": [unit["unit"]["episode"]["id"]]}
    ids["vocab"] = [e["id"] for s in unit.get("vocab", {}).get("sets", []) for e in s.get("exercises", [])]
    for section in ("reading", "listening"):
        ids[section] = [e["id"] for t in unit.get(section, {}).get("texts", [])
                        for e in t.get("exercises", [])]
    ids["grammar"] = [e["id"] for p in unit.get("grammar", {}).get("points", [])
                      for e in p.get("exercises", [])]
    ids["writing"] = [t["id"] for t in unit.get("writing", {}).get("tasks", [])]
    ids["chat"] = [r["id"] for r in unit.get("chat", {}).get("roleplays", [])]
    ids["culture"] = [unit["culture"]["id"]] if unit.get("culture") else []
    ids["selfcheck"] = [e["id"] for e in unit.get("selfcheck", {}).get("quiz", [])]
    return ids


def item_ids(unit):
    """Ids of everything in a unit that counts towards progress."""
    return [i for ids in part_item_ids(unit).values() for i in ids]


# ---------------------------------------------------------------------------------------------
# Chinese text with pinyin

CJK = re.compile(r"[〇一-鿿]+")
LATIN_WORD = re.compile(r"[A-Za-z0-9]+(?:[ '.-][A-Za-z0-9]+)*|\s+|.", re.S)


# Punctuation that must not start a line, and punctuation that must not end one.
CLOSING = set("，。！？、：；”’）》」』…—,.!?:;)%")
OPENING = set("“‘（《「『(")


def _plain(text):
    """Non-Chinese text in the same <ruby> boxes, with an empty pinyin slot, so it lines up with the
    characters around it. Latin words stay together; each punctuation mark gets its own box.
    Returns (text, html) pairs."""
    return [(piece, Markup(" ")) if piece.isspace() else (piece, Markup("<ruby>{}<rt></rt></ruby>").format(piece))
            for piece in LATIN_WORD.findall(text)]


def _keep_together(boxes):
    """Join the (text, html) boxes into HTML. A closing mark stays on the line of the box before it
    and an opening mark on the line of the box after it (each pair in a span.zh-nb), since every
    box is a place where the browser may otherwise break the line."""
    groups, glue_next = [], False
    for text, box in boxes:
        if text.isspace():
            groups.append([box])
            glue_next = False
        elif glue_next or (text in CLOSING and groups and not groups[-1][0] == " "):
            groups[-1].append(box)
            glue_next = text in OPENING
        else:
            groups.append([box])
            glue_next = text in OPENING
    return Markup("").join(g[0] if len(g) == 1 else Markup('<span class="zh-nb">') + Markup("").join(g)
                           + Markup("</span>") for g in groups)


_fixes_loaded = {}  # path -> mtime of content/pinyin.yaml last loaded


def _load_pinyin_fixes():
    """Teach pypinyin the corrections in content/pinyin.yaml (reloaded when the file changes)."""
    try:
        path = content_dir() / "pinyin.yaml"
    except RuntimeError:  # outside the app (e.g. a script): nothing to load
        return
    if not path.exists():
        return
    mtime = path.stat().st_mtime
    if _fixes_loaded.get(path) == mtime:
        return
    phrases = (_load(path).get("phrases") or {})
    load_phrases_dict({w: [[s] for s in py.split()] for w, py in phrases.items()
                       if len(py.split()) == len(w)})
    _fixes_loaded[path] = mtime


# pypinyin reads every 得 on its own as dé, but on its own it is nearly always the particle de
# (说得很好, 放得下). It stays dé before these characters (得到, 获得出, 得知 …), except 得到 after a verb,
# where 得 is again the particle (买得到, 找得到). 得 = děi needs a phrase in content/pinyin.yaml.
_DE_KEEP = set("到出分知意罪益体奖失病胜手")
_DE_VERBS = set("买找做看听想办收见拿吃用接猜赶来回等受跑走拿")


def _fix_de(run, readings):
    pos = 0
    for word in seg.cut(run):
        i, pos = pos, pos + len(word)
        if word != "得" or readings[i] != "dé":
            continue
        nxt = run[i + 1] if i + 1 < len(run) else ""
        prev = run[i - 1] if i else ""
        if nxt in _DE_KEEP and not (nxt == "到" and prev in _DE_VERBS):
            continue
        readings[i] = "de"


# 儿 after another character is usually the erhua suffix -r (哪儿 nǎr, 一点儿 yìdiǎnr), which pypinyin
# reads as a full ér. It stays ér in words where it means "child" (女儿, 儿子, 儿女, 儿童 …).
_ER_WORDS = {"女儿", "婴儿", "幼儿", "孤儿", "男儿", "健儿", "宠儿", "胎儿", "患儿", "托儿"}
_ER_NEXT = set("子女童科歌媳")


def _fix_er(run, readings):
    for i in range(1, len(run)):
        if run[i] != "儿" or readings[i] != "ér":
            continue
        if run[i - 1:i + 1] in _ER_WORDS or (i + 1 < len(run) and run[i + 1] in _ER_NEXT):
            continue
        readings[i] = "r"


# A 地 that the segmenter leaves on its own is the adverbial particle (慢慢地, 认真地);
# the noun comes inside a word (地上, 当地, 地方) or after a measure word (这块地).
_DI_NOUN_BEFORE = set("块片亩各本外")


def _fix_di(run, readings):
    pos = 0
    for word in seg.cut(run):
        i, pos = pos, pos + len(word)
        if word == "地" and readings[i] == "dì" and i and run[i - 1] not in _DI_NOUN_BEFORE:
            readings[i] = "de"


def ruby(text, overrides=None):
    """Chinese text as HTML <ruby> with pinyin above each character. Other text gets an empty slot.
    overrides maps a word to its pinyin, one syllable per character separated by spaces
    (e.g. {"得": "děi"}). CSS hides the pinyin when the learner turns it off."""
    if not CJK.search(text or ""):
        return escape(text or "")
    _load_pinyin_fixes()
    overrides = overrides or {}
    out, pos = [], 0
    for m in CJK.finditer(text):
        out += _plain(text[pos:m.start()])
        run = m.group()
        readings = [r[0] for r in pinyin(run, style=Style.TONE)]
        _fix_de(run, readings)
        _fix_er(run, readings)
        _fix_di(run, readings)
        for word, syllables in overrides.items():
            parts = syllables.split()
            for found in re.finditer(re.escape(word), run):
                if len(parts) == len(word):
                    readings[found.start():found.end()] = parts
        out += [(ch, Markup("<ruby>{}<rt>{}</rt></ruby>").format(ch, py)) for ch, py in zip(run, readings)]
        pos = m.end()
    out += _plain(text[pos:])
    return Markup('<span lang="zh-Hans">') + _keep_together(out) + Markup("</span>")


# A run of Chinese: starts with a character (or an opening quote or bracket before one) and may
# include Chinese punctuation.
ZH_RUN = re.compile(r"[“‘（《]*[〇一-鿿][〇一-鿿，。！？、：；“”‘’（）《》…·—]*")
TAG = re.compile(r"(<[^>]+>)")
DEL = re.compile(r"~~(.+?)~~")


def rich(text, overrides=None):
    """Markdown in English with Chinese examples (written 「like this」) as HTML. The Chinese gets
    pinyin; ~~struck-out~~ examples are marked as incorrect."""
    if not text:
        return Markup("")
    out = []
    for piece in TAG.split(md.markdown(text)):
        if piece.startswith("<"):
            out.append(piece)
            continue
        piece = piece.replace("「", "").replace("」", "")
        out.append(ZH_RUN.sub(lambda m: str(ruby(html.unescape(m.group()), overrides)), piece))
    result = "".join(out)
    result = DEL.sub(r'<del><span class="visually-hidden">Incorrect: </span>\1</del>', result)
    return Markup(result)


def bilingual(field):
    """An optional {zh, en} field as HTML: English as rich text, otherwise the Chinese with pinyin."""
    field = field or {}
    if field.get("en"):
        return rich(field["en"])
    return ruby(field.get("zh", ""))
