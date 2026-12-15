"""Check unit content files against docs/content-format.md.

    python3 tools/check_content.py            # all units in content/units/
    python3 tools/check_content.py 1 3        # units 1 and 3
    python3 tools/check_content.py --content tests/fixtures/content    # another content folder

Errors are problems the app could not handle (bad structure, unknown ids). Warnings are things an
author should look at: words learners don't know yet, vocabulary still missing, hero image still to come.
Texts written in traditional characters (`script: trad`) are checked in their simplified form.
Exit status 1 if there are errors.
"""

import re
import sys
from pathlib import Path

import yaml

from hsk import load_grammar, load_vocab

import importlib.util
_spec = importlib.util.spec_from_file_location("figures", Path(__file__).resolve().parent.parent / "app" / "figures.py")
charts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(charts)

try:
    from opencc import OpenCC
    _T2S = OpenCC("t2s")
    to_simplified = _T2S.convert
except ImportError:                      # outside the venv: traditional texts are checked as they are
    def to_simplified(text):
        return text

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
SECTIONS = ["unit", "vocab", "skill", "reading", "language", "task", "tutor", "extensive", "selfcheck"]
OPTIONAL = {"skill", "tutor"}            # a unit may leave these out; the app hides empty parts
ASSESSMENT_SECTIONS = ["unit", "reading", "extensive", "task", "selfcheck"]
FOCUS = {"gist", "scanning", "detail", "words", "structure", "argument", "written", "traditional", "english"}
KINDS = {"sign", "notice", "banner", "headline", "news", "email", "message", "article", "abstract",
         "report", "policy", "essay", "story", "dialogue", "table", "list", "letter", "review", "post"}
FIGURE_WORDS = ["单位", "资料来源", "资料", "来源", "注"]
ID_PATTERN = re.compile(r"^[a-z0-9\-一二三四五六七八九〇0-9]+$")
CJK_RUN = re.compile(r"[一-鿿]+")
EXERCISE_FIELDS = {
    "multiple_choice": ["options", "answer"],
    "true_false": ["statement", "answer"],
    "gap_fill": ["text", "answers"],
    "matching": ["pairs"],
    "word_order": ["tokens"],
    "sentence_order": ["sentences"],
    "select_word": ["tokens", "answer"],
}


class Report:
    def __init__(self, unit):
        self.unit, self.errors, self.warnings = unit, [], []

    def error(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"{where}: {msg}")


def load_yaml(path, report):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        report.error(path.name, f"YAML error: {exc}")
        return None


# ---------------------------------------------------------------------------------------------
# Vocabulary control: split Chinese text into words by longest match against everything we know.

class Lexicon:
    def __init__(self, unit_no, syllabus, vocab, names):
        self.known = {w for w, entries in vocab.items() if min(b for b, _ in entries) <= 3}
        self.hsk_band = {w: min(b for b, _ in e) for w, e in vocab.items()}
        self.taught = set()
        for u in syllabus["units"]:
            if u["unit"] <= unit_no:
                # Core and theme words of this and earlier units.
                for hsk, beyond in (("core", "beyond_core"), ("theme", "beyond_theme")):
                    self.taught.update((u.get(hsk) or "").split())
                    self.taught.update(w for w, _, _ in u.get(beyond) or [])
                # Words that are themselves a structure taught by now (e.g. 请勿、不得).
                for g in u.get("structures") or []:
                    self.taught.update(w for w in CJK_RUN.findall(g.get("focus", "")))
        self.names = {n[0] for n in names.get("names", [])}
        self.all_words = {w for w in vocab if CJK_RUN.fullmatch(w)} | self.taught | self.names
        self.max_len = max(len(w) for w in self.all_words)

    def problems(self, text, glosses=()):
        """Return a list of (word, reason) for words in text that learners may not know."""
        allowed = self.known | self.taught | self.names | set(glosses)
        words = self.all_words | set(glosses)
        max_len = max([self.max_len] + [len(g) for g in glosses])
        found = []
        # Words that mix Latin letters and characters (AA制) can't be split by CJK_RUN: remove them first.
        for w in allowed:
            if w in text and not CJK_RUN.fullmatch(w) and CJK_RUN.search(w):
                text = text.replace(w, " ")
        for run in CJK_RUN.findall(text):
            i, unknown = 0, ""
            while i < len(run):
                for size in range(min(max_len, len(run) - i), 0, -1):
                    piece = run[i:i + size]
                    if piece in words:
                        break
                else:
                    unknown += run[i]
                    i += 1
                    continue
                if unknown:
                    found.append((unknown, "not in any list"))
                    unknown = ""
                if piece not in allowed:
                    found.append((piece, f"HSK band {self.hsk_band[piece]}, not taught yet"))
                i += size
            if unknown:
                found.append((unknown, "not in any list"))
        return found


# ---------------------------------------------------------------------------------------------

def empty_keys(value):
    """Keys with no value anywhere in the data. In a flow map such as {en: As a postdoc, I ...}
    YAML silently turns the text after the comma into a key with no value."""
    if isinstance(value, dict):
        return [k for k, v in value.items() if v is None] + [k for v in value.values() for k in empty_keys(v)]
    if isinstance(value, list):
        return [k for v in value for k in empty_keys(v)]
    return []


def check_id(obj, where, seen, report):
    ident = obj.get("id") if isinstance(obj, dict) else None
    if not ident:
        report.error(where, "missing id")
        return
    if not ID_PATTERN.match(str(ident)):
        report.error(where, f"id '{ident}' has characters that are not allowed")
    if ident in seen:
        report.error(where, f"duplicate id '{ident}' (also in {seen[ident]})")
    seen[ident] = where


def check_text_block(block, where, ctx):
    report, seen = ctx["report"], ctx["ids"]
    check_id(block, where, seen, report)
    where = f"{where} [{block.get('id')}]"
    for key in ("kind", "title", "lines"):
        if key not in block:
            report.error(where, f"missing '{key}'")
    if block.get("kind") and block["kind"] not in KINDS:
        report.warn(where, f"kind '{block['kind']}' is not one of the usual kinds")
    trad = block.get("script") == "trad"
    if block.get("script") not in (None, "trad"):
        report.error(where, "script must be 'trad' or left out")
    if block.get("layout") not in (None, "vertical"):
        report.error(where, "layout must be 'vertical' or left out")
    simp = to_simplified if trad else (lambda t: t)
    glosses = [simp(g[0]) for g in block.get("glosses", []) if g] + [simp(w) for w in block.get("checked", [])]
    for g in block.get("glosses", []):
        if not (isinstance(g, list) and len(g) == 3):
            report.error(where, f"gloss {g} should be [word, pinyin, English]; quote English with commas")
    for word, syllables in (block.get("pinyin_overrides") or {}).items():
        # content.ruby() ignores an override unless it has one syllable per character
        if len(str(syllables).split()) != len(str(word)):
            report.error(where, f"pinyin override {word}: '{syllables}' needs one syllable per character")
    for n, line in enumerate(block.get("lines", []), 1):
        if "figure" in line:
            for problem in charts.problems(line["figure"]):
                report.error(f"{where} line {n}", problem)
            # 单位, 资料来源 and 注 are added by the app; the figure page explains them
            for text in charts.plain_lines(line["figure"]):
                check_words(simp(text), glosses + FIGURE_WORDS, f"{where} line {n} (figure)", ctx)
            continue
        if "zh" not in line:
            report.error(where, f"line {n} has no 'zh' or 'figure'")
            continue
        check_words(simp(line["zh"]), glosses, f"{where} line {n}", ctx)
    for ex in block.get("pre_exercises", []) + block.get("exercises", []):
        check_exercise(ex, where, ctx, glosses)


def check_words(text, glosses, where, ctx):
    for word, reason in ctx["lexicon"].problems(text, glosses):
        ctx["report"].warn(where, f"'{word}' — {reason}")


def zh_strings(value):
    """All Chinese strings inside an exercise field, for vocabulary checking."""
    if isinstance(value, str):
        return [value] if CJK_RUN.search(value) else []
    if isinstance(value, dict):
        return [s for k, v in value.items() if k != "en" for s in zh_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in zh_strings(v)]
    return []


def check_exercise(ex, where, ctx, glosses=()):
    report = ctx["report"]
    check_id(ex, where, ctx["ids"], report)
    where = f"{where} [{ex.get('id')}]"
    kind = ex.get("type")
    if kind not in EXERCISE_FIELDS:
        report.error(where, f"unknown exercise type '{kind}'")
        return
    for field in EXERCISE_FIELDS[kind]:
        if field not in ex:
            report.error(where, f"{kind} needs '{field}'")
    if kind == "multiple_choice" and "options" in ex:
        if not isinstance(ex.get("answer"), int) or not 0 <= ex["answer"] < len(ex["options"]):
            report.error(where, "answer must be the index of one of the options")
    if kind == "true_false" and ex.get("answer") not in (True, False, "not_mentioned"):
        report.error(where, "answer must be true, false or not_mentioned")
    if kind == "gap_fill" and "text" in ex:
        gaps = {int(g) for g in re.findall(r"\{(\d+)\}", ex["text"])}
        answers = {int(k) for k in ex.get("answers", {})}
        if gaps != answers:
            report.error(where, f"gaps {sorted(gaps)} don't match answers {sorted(answers)}")
        bank = ex.get("word_bank")
        if bank:
            for k, accepted in ex.get("answers", {}).items():
                if not any(a in bank for a in accepted):
                    report.error(where, f"no accepted answer for gap {k} is in the word bank")
    if kind == "word_order":
        for alt in ex.get("alternatives", []):
            if sorted(alt) != sorted(ex.get("tokens", [])):
                report.error(where, f"alternative {alt} doesn't use the same tokens")
    if kind == "select_word" and "tokens" in ex:
        answers = ex.get("answer") if isinstance(ex.get("answer"), list) else [ex.get("answer")]
        if not answers or not all(isinstance(a, int) and 0 <= a < len(ex["tokens"]) for a in answers):
            report.error(where, "answer must be the index (or a list of indexes) of tokens")
    if kind == "matching":
        for pair in ex.get("pairs", []):
            if not (isinstance(pair, list) and len(pair) == 2):
                report.error(where, f"pair {pair} should have two items")
    text_fields = {k: v for k, v in ex.items()
                   if k not in ("id", "type", "answer", "answers", "explanation", "translation", "checked")}
    accepted = list(glosses) + list(ex.get("checked", []))
    for s in zh_strings(text_fields):
        check_words(s.replace("{", " ").replace("}", " "), accepted, where, ctx)


# ---------------------------------------------------------------------------------------------

def is_assessment_dir(unit_dir, shared):
    n = int(unit_dir.name[4:])
    return any(u["unit"] == n and u.get("assessment") for u in shared["syllabus"]["units"])


def check_tags(ex, where, ctx):
    """Assessment questions say which skills (`focus`), units and structures they draw on, for the profile."""
    report, units = ctx["report"], ex.get("units")
    if not units:
        report.error(where, "assessment question needs 'units' (the units it draws on)")
    for u in units or []:
        if u not in ctx["taught_units"]:
            report.error(where, f"'units' names {u}, which is not a teaching unit")
    if not ex.get("focus"):
        report.error(where, "assessment question needs 'focus' (the skills it tests)")
    for f in ex.get("focus", []):
        if f not in FOCUS:
            report.error(where, f"unknown focus '{f}'")
    for code in ex.get("structures", []):
        if code not in ctx["taught_codes"]:
            report.error(where, f"structure {code} is not taught as a point in any unit")


def check_unit(unit_dir, shared):
    report = Report(unit_dir.name)
    data = {}
    assessment = is_assessment_dir(unit_dir, shared)
    for name in (ASSESSMENT_SECTIONS if assessment else SECTIONS):
        path = unit_dir / f"{name}.yaml"
        if not path.exists():
            if name not in OPTIONAL:
                report.error(path.name, "file missing")
            continue
        loaded = load_yaml(path, report)
        if loaded is not None:
            data[name] = loaded
            for key in empty_keys(loaded):
                report.error(path.name, f"'{key}' has no value. Unquoted text with a comma inside {{...}}? "
                                        "Put English text in quotes.")
    if "unit" not in data:
        return report

    unit_no = data["unit"].get("unit")
    plan = next((u for u in shared["syllabus"]["units"] if u["unit"] == unit_no), None)
    if plan is None:
        report.error("unit.yaml", f"unit {unit_no} is not in syllabus.yaml")
        return report
    ctx = {"report": report, "ids": {}, "dir": unit_dir,
           "lexicon": Lexicon(unit_no, shared["syllabus"], shared["vocab"], shared["names"]),
           "taught_units": {x["unit"] for x in shared["syllabus"]["units"] if not x.get("assessment")},
           "taught_codes": {g.get("code") or g.get("beyond") for x in shared["syllabus"]["units"]
                            for g in x.get("structures") or []}}
    if bool(data["unit"].get("assessment")) != assessment:
        report.error("unit.yaml", "'assessment: true' must match the unit's syllabus entry")

    # unit.yaml
    u = data["unit"]
    can_do = set()
    for cd in u.get("can_do", []):
        check_id(cd, "unit.yaml can_do", ctx["ids"], report)
        can_do.add(cd.get("id"))
    hero = u.get("hero")
    if hero:
        if not hero.get("alt"):
            report.error("unit.yaml", "hero needs 'alt' text (describe the image)")
        if not (ROOT / "app" / "static" / "img" / "hero" / str(hero.get("image"))).exists():
            report.warn("unit.yaml", f"hero image {hero.get('image')} not in app/static/img/hero/ yet "
                                     "(the placeholder is shown)")
    if not assessment:
        intro = u.get("intro")
        if not isinstance(intro, dict):
            report.error("unit.yaml", "missing 'intro'")
        else:
            check_id(intro, "unit.yaml intro", ctx["ids"], report)
            for k in ("overview", "questions"):
                if k not in intro:
                    report.error("unit.yaml intro", f"missing '{k}'")

    # Texts first: other sections refer to them.
    texts = {}
    for section in ("reading", "extensive"):
        for t in data.get(section, {}).get("texts", []):
            check_text_block(t, f"{section}.yaml", ctx)
            texts[t.get("id")] = section

    # vocab.yaml: core words in sets, theme words, word building.
    v = data.get("vocab", {})
    planned = set((plan.get("core") or "").split()) | {w for w, _, _ in plan.get("beyond_core") or []}
    listed = set()
    for vset in v.get("sets", []):
        check_id(vset, "vocab.yaml set", ctx["ids"], report)
        for w in vset.get("words", []):
            missing = [k for k in ("word", "pinyin", "en") if k not in w]
            if missing:
                report.error(f"vocab.yaml [{w.get('word')}]", f"missing {', '.join(missing)}")
            listed.add(w.get("word"))
            if "example" in w:
                check_words(w["example"].get("zh", ""), w.get("checked", []),
                            f"vocab.yaml [{w.get('word')}] example", ctx)
        for ex in vset.get("exercises", []):
            check_exercise(ex, f"vocab.yaml [{vset.get('id')}]", ctx)
    for w in sorted(listed - planned):
        report.error("vocab.yaml", f"core word '{w}' is not in this unit's syllabus entry")
    if planned - listed and not assessment:
        report.warn("vocab.yaml", f"{len(planned - listed)} of {len(planned)} core words still to add")
    planned_t = set((plan.get("theme") or "").split()) | {w for w, _, _ in plan.get("beyond_theme") or []}
    listed_t = set()
    for w in v.get("theme", []):
        where = f"vocab.yaml theme [{w.get('word')}]"
        missing = [k for k in ("word", "pinyin", "en") if k not in w]
        if missing:
            report.error(where, f"missing {', '.join(missing)}")
        if w.get("text") and w["text"] not in texts:
            report.error(where, f"text '{w['text']}' is not a reading or extensive reading text")
        listed_t.add(w.get("word"))
    for w in sorted(listed_t - planned_t):
        report.error("vocab.yaml", f"theme word '{w}' is not in this unit's syllabus entry")
    if planned_t - listed_t and not assessment:
        report.warn("vocab.yaml", f"{len(planned_t - listed_t)} of {len(planned_t)} theme words still to add")
    wb = v.get("word_building", {})
    for m in wb.get("morphemes", []):
        where = f"vocab.yaml morpheme [{m.get('morpheme')}]"
        for k in ("morpheme", "pinyin", "meaning", "examples"):
            if k not in m:
                report.error(where, f"missing '{k}'")
        for e in m.get("examples", []):
            if not (isinstance(e, list) and len(e) == 3):
                report.error(where, f"example {e} should be [word, pinyin, English]; quote English with commas")
    morphemes = [m.get("morpheme") for m in wb.get("morphemes", [])]
    for m in plan.get("morphemes") or []:
        if wb and m not in morphemes:
            report.warn("vocab.yaml", f"morpheme {m} from the syllabus is still to add")
    for ex in wb.get("exercises", []):
        check_exercise(ex, "vocab.yaml word_building", ctx,
                       [e[0] for m in wb.get("morphemes", []) for e in m.get("examples", []) if e])

    if assessment:
        if "intro" not in u:
            report.error("unit.yaml", "the assessment unit needs an 'intro'")
        for section in ("reading", "extensive"):
            for t in data.get(section, {}).get("texts", []):
                for ex in t.get("pre_exercises", []) + t.get("exercises", []):
                    check_tags(ex, f"{section}.yaml [{t.get('id')}] [{ex.get('id')}]", ctx)
        for cd in u.get("can_do", []):
            for n in cd.get("units", []):
                if n not in ctx["taught_units"]:
                    report.error(f"unit.yaml can_do [{cd.get('id')}]", f"'units' names {n}, which is not a teaching unit")
            for skill in cd.get("skills", []):
                if skill not in FOCUS:
                    report.error(f"unit.yaml can_do [{cd.get('id')}]", f"unknown skill '{skill}'")

    # skill.yaml and language.yaml: points with explanations, examples and exercises.
    for section in ("skill", "language"):
        for p in data.get(section, {}).get("points", []):
            key = p.get("code") or p.get("beyond") or (p.get("title") or {}).get("en")
            where = f"{section}.yaml [{key}]"
            if p.get("code") and p["code"] not in shared["grammar"]:
                report.error(where, "unknown HSK grammar code")
            for k in ("title", "explanation", "examples"):
                if k not in p:
                    report.error(where, f"missing '{k}'")
            checked = p.get("checked", [])   # words the author accepts here (examples are translated)
            for n, e in enumerate(p.get("examples", []), 1):
                check_words(e.get("zh", ""), checked, f"{where} example {n}", ctx)
            for ex in p.get("exercises", []):
                check_exercise(ex, where, ctx, checked)
    planned_g = {g.get("code") or g.get("beyond") for g in plan.get("structures") or []}
    listed_g = {p.get("code") or p.get("beyond") for p in data.get("language", {}).get("points", [])}
    for g in sorted(listed_g - planned_g):
        report.error("language.yaml", f"'{g}' is not a structure in this unit's syllabus entry")
    if planned_g - listed_g and not assessment:
        report.warn("language.yaml", f"{len(planned_g - listed_g)} of {len(planned_g)} structures still to add")

    # task.yaml: English tasks on a text.
    rubrics = shared["rubrics"]["rubrics"]
    for t in data.get("task", {}).get("tasks", []):
        check_id(t, "task.yaml", ctx["ids"], report)
        where = f"task.yaml [{t.get('id')}]"
        for k in ("title", "text", "task", "length", "rubric", "key_points", "model_answer"):
            if k not in t:
                report.error(where, f"missing '{k}'")
        if t.get("text") and t["text"] not in texts:
            report.error(where, f"text '{t['text']}' is not a text in this unit")
        if t.get("rubric") and t["rubric"] not in rubrics:
            report.error(where, f"unknown rubric '{t['rubric']}'")
        for g in t.get("key_points", []):
            check_id(g, where + " key point", ctx["ids"], report)

    # tutor.yaml: AI tutor sessions on a text.
    for r in data.get("tutor", {}).get("sessions", []):
        check_id(r, "tutor.yaml", ctx["ids"], report)
        where = f"tutor.yaml [{r.get('id')}]"
        for k in ("title", "text", "focus", "opening", "questions", "goals", "rubric"):
            if k not in r:
                report.error(where, f"missing '{k}'")
        if r.get("text") and r["text"] not in texts:
            report.error(where, f"text '{r['text']}' is not a text in this unit")
        if r.get("rubric") and r["rubric"] not in rubrics:
            report.error(where, f"unknown rubric '{r['rubric']}'")
        for g in r.get("goals", []):
            check_id(g, where + " goal", ctx["ids"], report)

    # selfcheck.yaml
    s = data.get("selfcheck", {})
    for cd in s.get("ratings", []):
        if cd not in can_do:
            report.error("selfcheck.yaml", f"rating '{cd}' is not a can-do id in unit.yaml")
    for ex in s.get("quiz", []):
        check_exercise(ex, "selfcheck.yaml quiz", ctx)

    return report


def main(args):
    global CONTENT
    if "--content" in args:
        i = args.index("--content")
        CONTENT = (ROOT / args[i + 1]).resolve()
        args = args[:i] + args[i + 2:]
    shared = {
        "syllabus": yaml.safe_load((CONTENT / "syllabus.yaml").read_text(encoding="utf-8")),
        "names": (yaml.safe_load((CONTENT / "names.yaml").read_text(encoding="utf-8"))
                  if (CONTENT / "names.yaml").exists() else {}) or {},
        "rubrics": yaml.safe_load((CONTENT / "rubrics.yaml").read_text(encoding="utf-8")),
        "vocab": load_vocab(),
        "grammar": load_grammar(),
    }
    dirs = sorted((CONTENT / "units").glob("unit*"))
    if args:
        dirs = [d for d in dirs if int(d.name[4:]) in {int(a) for a in args}]
    failed = False
    for entry in shared["names"].get("names", []):
        if not (isinstance(entry, list) and len(entry) == 3):
            print(f"ERROR   names.yaml: {entry} should be [name, pinyin, English]; quote English with commas")
            failed = True
    for d in dirs:
        r = check_unit(d, shared)
        print(f"== {d.name}: {len(r.errors)} errors, {len(r.warnings)} warnings")
        for e in r.errors:
            print("ERROR  ", e)
        for w in r.warnings:
            print("warning", w)
        failed |= bool(r.errors)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
