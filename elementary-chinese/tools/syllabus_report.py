"""Check content/syllabus.yaml against the HSK lists and write docs/syllabus.md.

    python3 tools/syllabus_report.py           # check, print problems, write the report
    python3 tools/syllabus_report.py --check   # check only

Exit status 1 if there are errors (unknown word or grammar code). Warnings are listed but allowed.
"""

import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from hsk import load_grammar, load_vocab

ROOT = Path(__file__).resolve().parent.parent
SYLLABUS = ROOT / "content" / "syllabus.yaml"
REPORT = ROOT / "docs" / "syllabus.md"


def main(check_only=False):
    vocab, grammar = load_vocab(), load_grammar()
    units = yaml.safe_load(SYLLABUS.read_text(encoding="utf-8"))["units"]
    errors, warnings = [], []

    word_units = defaultdict(list)   # word -> units it is taught in
    code_units = defaultdict(list)   # grammar code -> [(unit, focus)]
    for u in units:
        n = u["unit"]
        for w in u["vocab"].split():
            word_units[w].append(n)
            if w not in vocab:
                errors.append(f"Unit {n}: '{w}' is not in the HSK lists (move it to beyond_vocab?)")
        for w, _, _ in u.get("beyond_vocab", []):
            word_units[w].append(n)
            if w in vocab:
                bands = "/".join(str(b) for b, _ in vocab[w])
                warnings.append(f"Unit {n}: beyond-HSK word '{w}' is in band {bands}")
        for g in u["grammar"]:
            if "code" in g:
                if g["code"] not in grammar:
                    errors.append(f"Unit {n}: unknown grammar code {g['code']}")
                code_units[g["code"]].append((n, g.get("focus")))
        for c in u.get("review", []):
            if c not in grammar:
                errors.append(f"Unit {n}: unknown review code {c}")

    for w, ns in word_units.items():
        if len(ns) > 1:
            warnings.append(f"'{w}' is new in more than one unit: {ns}")
    for c, uses in code_units.items():
        if len(uses) > 1 and any(f is None for _, f in uses):
            warnings.append(f"Grammar {c} is taught in units {[n for n, _ in uses]} without a focus on each")

    for msg in errors:
        print("ERROR  ", msg)
    for msg in warnings:
        print("warning", msg)
    print(f"{len(errors)} errors, {len(warnings)} warnings")
    if not check_only:
        REPORT.write_text(render(units, vocab, grammar, word_units, code_units, warnings),
                          encoding="utf-8")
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


def render(units, vocab, grammar, word_units, code_units, warnings):
    units = [u for u in units if not u.get("assessment")]  # no new words or grammar
    out = ["# Elementary Chinese — vocabulary and grammar by unit", "",
           "Generated from `content/syllabus.yaml` by `tools/syllabus_report.py`. Do not edit by hand.", "",
           "The course is loosely based on the 2021 HSK standard. Coverage figures are for information:",
           "complete coverage is not a goal.", ""]

    # Summary
    hsk_words = [w for w in word_units if w in vocab]
    used_band = Counter(band_of(w, vocab) for w in hsk_words)
    beyond = sum(len(u.get("beyond_vocab", [])) for u in units)
    totals = {4: 1000, 5: 1071}
    g_used = Counter(grammar[c]["level"] for c in code_units if c in grammar)
    g_total = Counter(g["level"] for g in grammar.values())
    beyond_g = sum(1 for u in units for g in u["grammar"] if "beyond" in g)
    out += ["## Summary", "",
            "| | Count | Of HSK list |", "|---|---|---|",
            f"| Band 4 words | {used_band[4]} | {used_band[4] * 100 // totals[4]}% of {totals[4]} |",
            f"| Band 5 words | {used_band[5]} | {used_band[5] * 100 // totals[5]}% of {totals[5]} |",
            f"| Band 1–3 words (likely new to some learners) | {sum(used_band[b] for b in (1, 2, 3))} | — |",
            f"| Beyond-HSK words | {beyond} | — |",
            f"| **New words in total** | **{len(hsk_words) + beyond}** | |",
            f"| Level 4 grammar points | {g_used[4]} | {g_used[4] * 100 // g_total[4]}% of {g_total[4]} |",
            f"| Level 5 grammar points | {g_used[5]} | {g_used[5] * 100 // g_total[5]}% of {g_total[5]} |",
            f"| Grammar beyond Level 5 | {beyond_g} | — |", ""]

    out += ["### Words per unit", "", "| Unit | Band 4 | Band 5 | Band 1–3 | Beyond HSK | Total |",
            "|---|---|---|---|---|---|"]
    for u in units:
        c = Counter(band_of(w, vocab) for w in u["vocab"].split() if w in vocab)
        b = len(u.get("beyond_vocab", []))
        low = c[1] + c[2] + c[3]
        out.append(f"| {u['unit']} {u['title_zh']} | {c[4]} | {c[5]} | {low} | {b} | {c[4] + c[5] + low + b} |")
    out.append("")

    missing4 = [c for c, g in grammar.items() if g["level"] == 4 and c not in code_units]
    out += ["### Level 4 grammar points not taught as new points", ""]
    out += [f"- 【{c}】{grammar[c]['title']}" for c in sorted(missing4)] or ["- none"]
    out.append("")

    # Units
    for u in units:
        out += [f"## Unit {u['unit']} · {u['title_zh']} {u['title_en']}", "", "### Grammar", ""]
        for g in u["grammar"]:
            if "code" in g:
                info = grammar.get(g["code"], {"level": "?", "title": "?"})
                focus = f" — focus: {g['focus']}" if g.get("focus") else ""
                out.append(f"- 【{g['code']}】{info['title']} (Level {info['level']}){focus}")
            else:
                out.append(f"- {g['beyond']} (beyond Level 5) — {g.get('note', '')}")
        if u.get("review"):
            out.append("- Review: " + "; ".join(
                f"【{c}】{grammar[c]['title']}" for c in u["review"] if c in grammar))
        out += ["", "### Vocabulary", "", "| Word | Pinyin | Band |", "|---|---|---|"]
        for w in u["vocab"].split():
            if w in vocab:
                out.append(f"| {w} | {pinyin_of(w, vocab)} | {band_of(w, vocab)} |")
            else:
                out.append(f"| {w} | ? | not found |")
        for w, py, en in u.get("beyond_vocab", []):
            out.append(f"| {w} | {py} | beyond HSK: {en} |")
        out.append("")

    if warnings:
        out += ["## Warnings", ""] + [f"- {w}" for w in warnings] + [""]
    return fix_ocr("\n".join(out))


if __name__ == "__main__":
    sys.exit(main(check_only="--check" in sys.argv))
