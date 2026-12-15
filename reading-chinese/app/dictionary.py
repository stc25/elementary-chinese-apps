"""CC-CEDICT for tap-to-gloss and word splitting.

The dictionary file (data/cedict/cedict_ts.u8.gz, CC BY-SA 4.0) is turned into an SQLite index in the
instance folder the first time it is needed, so the app starts quickly and keeps little in memory.
Lookups go through lookup(); words() gives the set of dictionary words for splitting text into words.
"""

import gzip
import os
import re
import sqlite3
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "cedict" / "cedict_ts.u8.gz"
LINE = re.compile(r"^(\S+) (\S+) \[([^\]]*)\] /(.*)/\s*$")
_lock = threading.Lock()
_words = None


def _index_path():
    from flask import current_app, has_app_context
    folder = Path(current_app.instance_path) if has_app_context() else ROOT / "instance"
    return folder / "dictionary.sqlite"


# --- Pinyin with tone numbers (CEDICT: "fa1 zhan3") to tone marks ("fāzhǎn") ----------------

MARKS = {"a": "āáǎàa", "e": "ēéěèe", "i": "īíǐìi", "o": "ōóǒòo", "u": "ūúǔùu", "ü": "ǖǘǚǜü"}


def _syllable(syl):
    m = re.fullmatch(r"([A-Za-zü:]+)([1-5])", syl)
    if not m:
        return syl.replace("u:", "ü")
    letters, tone = m.group(1).replace("u:", "ü").replace("v", "ü"), int(m.group(2))
    low = letters.lower()
    if "a" in low:
        i = low.index("a")
    elif "e" in low:
        i = low.index("e")
    elif "ou" in low:
        i = low.index("o")
    else:
        vowels = [k for k, ch in enumerate(low) if ch in "aeiouü"]
        if not vowels:
            return letters
        i = vowels[-1]
    mark = MARKS[low[i]][tone - 1]
    if letters[i].isupper():
        mark = mark.upper()
    return letters[:i] + mark + letters[i + 1:]


def tone_marks(numbered):
    """'fa1 zhan3' -> 'fāzhǎn'; 'Bei3 jing1' -> 'Běijīng'. Letters and digits elsewhere are kept."""
    return "".join(_syllable(s) for s in numbered.split())


# --- Index ---------------------------------------------------------------------------------------

def _build(path):
    tmp = path.with_suffix(".tmp")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    con.execute("CREATE TABLE entries (simp TEXT, trad TEXT, pinyin TEXT, defs TEXT, line INTEGER)")
    rows = []
    with gzip.open(SOURCE, "rt", encoding="utf-8") as f:
        for n, line in enumerate(f):
            if line.startswith("#"):
                continue
            m = LINE.match(line)
            if m:
                trad, simp, py, defs = m.groups()
                rows.append((simp, trad, py, defs, n))
    con.executemany("INSERT INTO entries VALUES (?, ?, ?, ?, ?)", rows)
    con.execute("CREATE INDEX entries_simp ON entries (simp)")
    con.commit()
    con.close()
    os.replace(tmp, path)


def _connect():
    """A read-only connection to the index, built first if it is missing or older than the source."""
    path = _index_path()
    with _lock:
        if not path.exists() or path.stat().st_mtime < SOURCE.stat().st_mtime:
            path.parent.mkdir(parents=True, exist_ok=True)
            _build(path)
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def available():
    return SOURCE.exists()


def words():
    """The set of simplified dictionary words of two or more characters."""
    global _words
    if _words is None:
        if not available():
            _words = frozenset()
        else:
            con = _connect()
            _words = frozenset(r[0] for r in con.execute(
                "SELECT DISTINCT simp FROM entries WHERE length(simp) > 1"))
            con.close()
    return _words


_PINYIN_REF = re.compile(r"\[([A-Za-z:]+[1-5](?: [A-Za-z:]+[1-5])*)\]")
_TRAD_SIMP = re.compile(r"([^\s|,;()\[\]]+)\|([^\s|,;()\[\]]+)")


def readable(meaning):
    """CEDICT notation for people: 'CL:所[suo3]' -> 'measure word: 所[suǒ]', '蘇軾|苏轼' -> '苏轼'."""
    meaning = _TRAD_SIMP.sub(r"\2", meaning)
    meaning = _PINYIN_REF.sub(lambda m: "[" + tone_marks(m.group(1)) + "]", meaning)
    return re.sub(r"^CL:", "measure word: ", meaning)


_MINOR = re.compile(r"^(old |archaic |)variant of |^surname |^see |^used in ", re.I)


def lookup(word, limit=4):
    """Dictionary entries for a simplified word: [{"trad", "pinyin", "meanings"}], most useful first.
    Entries that are only variants, surnames or cross-references come last."""
    if not available():
        return []
    con = _connect()
    rows = con.execute("SELECT trad, pinyin, defs FROM entries WHERE simp = ? ORDER BY line", (word,)).fetchall()
    con.close()
    entries = []
    for trad, py, defs in rows:
        meanings = [d for d in defs.split("/") if d]
        minor = all(_MINOR.search(d) for d in meanings)
        entries.append((minor, py[:1].isupper(), {"trad": trad, "pinyin": tone_marks(py), "meanings": [readable(d) for d in meanings[:6]]}))
    entries.sort(key=lambda e: (e[0], e[1]))      # proper names (capitalised pinyin) after common words
    return [e[2] for e in entries[:limit]]
