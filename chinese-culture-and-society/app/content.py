"""Read course content from the YAML files in content/. Files are re-read when they change on disk,
so content edits show up without restarting the app."""

import html
import re
from pathlib import Path

import markdown as md
import opencc
import yaml
from flask import current_app, g, has_app_context
from markupsafe import Markup, escape
from pypinyin import Style, load_phrases_dict, pinyin
from pypinyin.seg.mmseg import seg

SECTIONS = ["unit", "vocab", "reading", "extensive", "listening", "grammar", "classical",
            "writing", "chat", "background", "selfcheck"]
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
    """True for the formative assessment unit (no vocabulary, grammar or background of its own)."""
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
    """The unit's new active words, for the chat partner to draw on."""
    return [w["word"] for s in unit.get("vocab", {}).get("sets", []) for w in s.get("words", [])]


def part_item_ids(unit):
    """Ids of everything that counts towards progress, by unit part (intro, vocab, …)."""
    intro = unit["unit"].get("intro") or {}
    ids = {"intro": [intro["id"]] if "id" in intro else []}
    ids["vocab"] = [e["id"] for s in unit.get("vocab", {}).get("sets", []) for e in s.get("exercises", [])]
    for section in ("reading", "extensive", "listening"):
        ids[section] = [e["id"] for t in unit.get(section, {}).get("texts", [])
                        for e in t.get("exercises", [])]
    ids["grammar"] = [e["id"] for p in unit.get("grammar", {}).get("points", [])
                      for e in p.get("exercises", [])]
    ids["classical"] = [e["id"] for e in unit.get("classical", {}).get("exercises", [])]
    ids["writing"] = [t["id"] for t in unit.get("writing", {}).get("tasks", [])]
    ids["chat"] = [r["id"] for r in unit.get("chat", {}).get("roleplays", [])]
    ids["background"] = [unit["background"]["id"]] if unit.get("background") else []
    ids["selfcheck"] = [e["id"] for e in unit.get("selfcheck", {}).get("quiz", [])]
    return ids


def item_ids(unit):
    """Ids of everything in a unit that counts towards progress."""
    return [i for ids in part_item_ids(unit).values() for i in ids]


def unit_glossary(unit):
    """{word: {"pinyin", "en", "source"}} for every word the unit itself explains: active and
    recognition words, glosses in its texts, classical words and key terms. Used by tap-to-gloss
    before the general dictionary, and to keep these words together when text is split into words."""
    found = {}

    def add(word, py, en, source):
        if word and CJK.search(word):
            found.setdefault(word, {"pinyin": py, "en": en, "source": source})

    for s in unit.get("vocab", {}).get("sets", []):
        for w in s.get("words", []):
            add(w.get("word"), w.get("pinyin", ""), w.get("en", ""), "Active word in this unit")
    for w in unit.get("vocab", {}).get("recognition", []):
        add(w.get("word"), w.get("pinyin", ""), w.get("en", ""), "Word to recognise in this unit")
    for section in ("reading", "extensive", "listening"):
        for t in unit.get(section, {}).get("texts", []):
            for word, py, en in t.get("glosses", []):
                add(word, py, en, "Explained in this unit")
    for item in unit.get("classical", {}).get("items", []):
        for word, py, en in item.get("words", []):
            add(word, py, en, "Classical word")
    for word, py, en in (unit.get("background") or {}).get("key_terms", []):
        add(word, py, en, "Key term")
    return found


# ---------------------------------------------------------------------------------------------
# Traditional characters. Text is written in simplified characters; the server converts it with
# OpenCC (Taiwan standard: 為, 裡, 麵) and content/traditional.yaml fixes what OpenCC gets wrong. Both
# forms go into the page and CSS shows the one the learner chose (class script-trad on <html>).

_opencc = None


def _converter():
    global _opencc
    if _opencc is None:
        _opencc = opencc.OpenCC("s2tw")
    return _opencc


def _traditional_fixes():
    if not has_app_context():
        return {}
    path = content_dir() / "traditional.yaml"
    return (_load(path).get("phrases") or {}) if path.exists() else {}


def traditional(text):
    """The text in traditional characters, character for character (same length as the input)."""
    conv = _converter().convert(text)
    if len(conv) != len(text):          # never expected with s2tw, but keep the alignment safe
        conv = "".join(_converter().convert(ch) or ch for ch in text)
    chars = list(conv)
    for simp, trad in _traditional_fixes().items():
        if len(simp) == len(trad):
            for m in re.finditer(re.escape(simp), text):
                chars[m.start():m.end()] = list(trad)
    return "".join(chars)


def _both(simp, trad):
    """Simplified and traditional forms, of which CSS shows one."""
    if simp == trad:
        return escape(simp)
    return Markup('<span class="zh-s">{}</span><span class="zh-t" lang="zh-Hant">{}</span>').format(simp, trad)


def script(text):
    """Chinese text without pinyin (titles, word lists), in the learner's choice of characters."""
    text = text or ""
    if not CJK.search(text):
        return escape(text)
    return _both(text, traditional(text))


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


_HSK_DIR = Path(__file__).resolve().parent.parent / "HSK"
_hsk_bands = None
_seg_fixes = {"mtime": None, "words": set(), "splits": {}}


def _hsk_words():
    """{word: lowest band} from the 2021 HSK lists in HSK/ (band 7-9 counts as 7)."""
    global _hsk_bands
    if _hsk_bands is None:
        import csv
        _hsk_bands = {}
        for path in _HSK_DIR.glob("hsk30-band*.txt"):
            with open(path, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    band = int(row["band"][0])
                    for w in row["word"].replace("｜", "|").split("|"):
                        w = w.strip()
                        if w:
                            _hsk_bands[w] = min(_hsk_bands.get(w, 9), band)
    return _hsk_bands


def _segmentation_fixes():
    """Course-wide corrections from content/segmentation.yaml (reloaded when the file changes):
    extra words to keep together, and phrases with a fixed split."""
    try:
        path = content_dir() / "segmentation.yaml"
    except RuntimeError:  # outside the app: no corrections
        return _seg_fixes
    mtime = path.stat().st_mtime if path.exists() else None
    if mtime != _seg_fixes["mtime"]:
        data = _load(path) if mtime else {}
        _seg_fixes.update(mtime=mtime, words=set(data.get("words") or ()),
                          splits={k: str(v).split() for k, v in (data.get("splits") or {}).items()})
    return _seg_fixes


def segment(run, known=()):
    """Split a run of Chinese characters into words, for tap-to-gloss.

    Plain longest match goes wrong where the dictionary holds a fragment (不顺利 → 不顺 | 利, 不知道 →
    不知 | 道), so this finds the split with the lowest total cost: a word the unit explains (known) or a
    course-wide extra word costs 1, an HSK word slightly more the higher its band, any other CC-CEDICT
    word 1.5, and a single character that is not an HSK word 1.5. Phrases listed under splits in
    content/segmentation.yaml are always split as given."""
    from . import dictionary
    fixes = _segmentation_fixes()
    known = set(known) | fixes["words"]
    hsk, dict_words = _hsk_words(), dictionary.words()
    cuts = set()   # positions where a fixed split forces a word boundary
    for phrase, parts in fixes["splits"].items():
        if "".join(parts) != phrase:
            continue
        for m in re.finditer(re.escape(phrase), run):
            pos = m.start()
            for part in parts:
                cuts.update((pos, pos + len(part)))
                known.add(part)
                pos += len(part)

    def cost(word):
        if word in known:
            return 1.0
        if word in hsk:
            return 1.0 + 0.03 * (hsk[word] - 1)
        return 1.5

    n = len(run)
    best = [None] * (n + 1)   # best[j] = (cost, single characters, size of the last word)
    best[0] = (0.0, 0, 0)
    for j in range(1, n + 1):
        for size in range(1, min(8, j) + 1):
            i = j - size
            word = run[i:j]
            if best[i] is None or any(i < c < j for c in cuts):
                continue
            if size > 1 and word not in known and word not in hsk and word not in dict_words:
                continue
            cand = (best[i][0] + cost(word), best[i][1] + (size == 1), size)
            if best[j] is None or cand[:2] < best[j][:2]:   # on a tie keep the longer last word
                best[j] = cand
    words, j = [], n
    while j:
        size = best[j][2]
        words.append(run[j - size:j])
        j -= size
    return words[::-1]


def ruby(text, overrides=None, words=False):
    """Chinese text as HTML <ruby> with pinyin above each character. Other text gets an empty slot.
    overrides maps a word to its pinyin, one syllable per character separated by spaces
    (e.g. {"得": "děi"}). CSS hides the pinyin when the learner turns it off.
    Each character carries its traditional form too (see traditional()). With words=True, each word is
    wrapped in span.zh-w for tap-to-gloss; the unit's own words (g.gloss_words) are kept together."""
    if not CJK.search(text or ""):
        return escape(text or "")
    _load_pinyin_fixes()
    overrides = overrides or {}
    known = (g.get("gloss_words") or ()) if words and has_app_context() else ()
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
        trad = traditional(run)
        boxes = [Markup("<ruby>{}<rt>{}</rt></ruby>").format(_both(ch, t), py)
                 for ch, t, py in zip(run, trad, readings)]
        if words:
            i = 0
            for word in segment(run, known):
                html = Markup("").join(boxes[i:i + len(word)])
                out.append((word, Markup('<span class="zh-w" data-w="{}">{}</span>').format(word, html)))
                i += len(word)
        else:
            out += list(zip(run, boxes))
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
