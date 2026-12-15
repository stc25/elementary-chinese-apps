"""Check content/syllabus.yaml against the HSK lists and write docs/syllabus.md.

    python3 tools/syllabus_report.py           # check, print problems, write the report
    python3 tools/syllabus_report.py --check   # check only

Each unit has core words (`core`, `beyond_core`: practised in spaced repetition) and theme words
(`theme`, `beyond_theme`: glossed in the texts, not drilled), structure points (`structures`) and the
morphemes of its word-building section (`morphemes`). Exit status 1 if there are
errors (unknown word or grammar code). Warnings are listed but allowed.
"""

import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from hsk import load_grammar, load_vocab, vocab_files

ROOT = Path(__file__).resolve().parent.parent
SYLLABUS = ROOT / "content" / "syllabus.yaml"
REPORT = ROOT / "docs" / "syllabus.md"
KINDS = (("core", "core", "beyond_core"), ("theme", "theme", "beyond_theme"))


def band_label(band):
    return "7–9" if band == 7 else str(band)


def unit_words(u):
    """{kind: ([HSK words], [[word, pinyin, English], …])} for one unit."""
    return {kind: ((u.get(hsk) or "").split(), u.get(beyond) or []) for kind, hsk, beyond in KINDS}


def main(check_only=False):
    vocab, grammar = load_vocab(), load_grammar()
    units = yaml.safe_load(SYLLABUS.read_text(encoding="utf-8"))["units"]
    errors, warnings = [], []

    word_units = defaultdict(list)   # word -> [(unit, kind)]
    code_units = defaultdict(list)   # grammar code -> [(unit, focus)]
    for u in units:
        n = u["unit"]
        for kind, (hsk_words, beyond) in unit_words(u).items():
            for w in hsk_words:
                word_units[w].append((n, kind))
                if w not in vocab:
                    errors.append(f"Unit {n}: {kind} word '{w}' is not in the HSK lists (move it to beyond_…?)")
                elif max(b for b, _ in vocab[w]) <= 2:
                    warnings.append(f"Unit {n}: {kind} word '{w}' is in Band 1–2 (counts as known)")
            for w, _, _ in beyond:
                word_units[w].append((n, kind))
                if w in vocab:
                    bands = "/".join(band_label(b) for b, _ in vocab[w])
                    warnings.append(f"Unit {n}: beyond-HSK word '{w}' is in band {bands}")
        for g in u.get("structures") or []:
            if "code" in g:
                if g["code"] not in grammar:
                    errors.append(f"Unit {n}: unknown grammar code {g['code']}")
                code_units[g["code"]].append((n, g.get("focus")))
        for c in u.get("review") or []:
            if c not in grammar:
                errors.append(f"Unit {n}: unknown review code {c}")

    for w, uses in word_units.items():
        if len(uses) > 1:
            warnings.append(f"'{w}' is new in more than one place: {uses}")
    for c, uses in code_units.items():
        if len(uses) > 1 and any(f is None for _, f in uses):
            warnings.append(f"Grammar {c} is taught in units {[n for n, _ in uses]} without a focus on each")

    for msg in errors:
        print("ERROR  ", msg)
    for msg in warnings:
        print("warning", msg)
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    if not check_only:
        REPORT.write_text(render(units, vocab, grammar, code_units, warnings), encoding="utf-8")
        print(f"wrote {REPORT.relative_to(ROOT)}")
    return 1 if errors else 0


def band_of(word, vocab):
    """The highest band at or above 4 if there is one, otherwise the lowest band."""
    bands = [b for b, _ in vocab[word]]
    high = [b for b in bands if b >= 4]
    return min(high) if high else min(bands)


def pinyin_of(word, vocab):
    band = band_of(word, vocab)
    return next(p for b, p in vocab[word] if b == band)


OCR_FIXES = {"者15/也": "都/也", "名声/可是": "但是/可是", "名重词": "名量词"}


def fix_ocr(text):
    for wrong, right in OCR_FIXES.items():
        text = text.replace(wrong, right)
    return text


def render(units, vocab, grammar, code_units, warnings):
    units = [u for u in units if not u.get("assessment")]  # no new words or grammar
    bands = list(vocab_files())
    out = ["# Reading Chinese — vocabulary and structures by unit", "",
           "Generated from `content/syllabus.yaml` by `tools/syllabus_report.py`. Do not edit by hand.", "",
           "The course is loosely based on the 2021 HSK standard. Coverage figures are for information:",
           "complete coverage is not a goal.", ""]

    # Words per unit, by kind and band
    head = " | ".join(f"B{band_label(b)}" for b in bands)
    out += ["## Words per unit", "",
            f"| Unit | Kind | {head} | Beyond HSK | Total |",
            "|---|---|" + "---|" * len(bands) + "---|---|"]
    totals = Counter()
    for u in units:
        for kind, (hsk_words, beyond) in unit_words(u).items():
            c = Counter(band_of(w, vocab) for w in hsk_words if w in vocab)
            total = sum(c.values()) + len(beyond)
            totals[kind] += total
            cells = " | ".join(str(c[b]) for b in bands)
            out.append(f"| {u['unit']} {u['title_zh']} | {kind} | {cells} | {len(beyond)} | {total} |")
    out += ["", f"Total: {totals['core']} core and {totals['theme']} theme words.", ""]

    g_used = Counter(grammar[c]["level"] for c in code_units if c in grammar)
    g_total = Counter(g["level"] for g in grammar.values())
    out += ["## Structure points from the HSK grammar lists", "", "| Level | Points taught | In the HSK list |", "|---|---|---|"]
    out += [f"| {lvl} | {g_used[lvl]} | {g_total[lvl]} |" for lvl in sorted(g_total) if lvl >= 4]
    out.append("")

    for u in units:
        out += [f"## Unit {u['unit']} · {u['title_zh']} {u['title_en']}", ""]
        if u.get("genre"):
            out += [f"Genre: {u['genre']}. Theme: {u.get('topic', '')}.", ""]
        if u.get("morphemes"):
            out += ["Word building: " + "、".join(u["morphemes"]), ""]
        out += ["### Structures", ""]
        for g in u.get("structures") or []:
            if "code" in g:
                info = grammar.get(g["code"], {"level": "?", "title": "?"})
                focus = f" — focus: {g['focus']}" if g.get("focus") else ""
                out.append(f"- 【{g['code']}】{info['title']} (Level {info['level']}){focus}")
            else:
                out.append(f"- {g['beyond']} (beyond the HSK lists) — {g.get('note', '')}")
        if not u.get("structures"):
            out.append("- (not yet planned)")
        if u.get("review"):
            out.append("- Review: " + "; ".join(
                f"【{c}】{grammar[c]['title']}" for c in u["review"] if c in grammar))
        for kind, (hsk_words, beyond) in unit_words(u).items():
            out += ["", f"### {kind.capitalize()} words", ""]
            if not hsk_words and not beyond:
                out.append("(not yet planned)")
                continue
            out += ["| Word | Pinyin | Band |", "|---|---|---|"]
            for w in hsk_words:
                if w in vocab:
                    out.append(f"| {w} | {pinyin_of(w, vocab)} | {band_label(band_of(w, vocab))} |")
                else:
                    out.append(f"| {w} | ? | not found |")
            out += [f"| {w} | {py} | beyond HSK: {en} |" for w, py, en in beyond]
        out.append("")

    if warnings:
        out += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    return fix_ocr("\n".join(out))


if __name__ == "__main__":
    sys.exit(main(check_only="--check" in sys.argv))
