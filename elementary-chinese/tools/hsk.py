"""Load the 2021 HSK vocabulary and grammar lists from HSK/."""

import csv
import re
from pathlib import Path

HSK_DIR = Path(__file__).resolve().parent.parent / "HSK"
LEVEL_CHARS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}
CHAR_FOR_LEVEL = {v: k for k, v in LEVEL_CHARS.items()}

# A grammar heading looks like 【四18】作为. The source files contain some OCR slips, e.g. 【二06】
# inside the Level 3 file, or ］ for 】. We therefore take the level from the file, not the code.
GRAMMAR_HEADING = re.compile(r"^【\s*([一二三四五])\s*(\d+)\s*[】］]\s*(.*)$")


def load_vocab():
    """Return {word: [(band, pinyin), ...]}. A word may be listed in several bands."""
    vocab = {}
    for band in range(1, 6):
        with open(HSK_DIR / f"hsk30-band{band}.txt", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                vocab.setdefault(row["word"], []).append((band, row["pinyin"]))
    return vocab


def load_grammar():
    """Return {code: {"level", "title", "examples"}}, with codes such as '四18'."""
    grammar = {}
    for level in range(1, 6):
        current = None
        for line in (HSK_DIR / f"HSK {level}.txt").read_text(encoding="utf-8").splitlines():
            line = line.strip()
            m = GRAMMAR_HEADING.match(line)
            if m:
                code = f"{CHAR_FOR_LEVEL[level]}{int(m.group(2)):02d}"
                current = {"level": level, "title": m.group(3).strip(), "examples": []}
                grammar[code] = current
            elif current and line and not line.startswith("A."):
                current["examples"].append(line)
    return grammar
