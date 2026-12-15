"""Automatically marked exercises: what the page shows, and marking on the server.

The correct answers never go into the page. The browser sends the learner's response to
/unit/<n>/check/<item_id>, and `mark` compares it with the YAML. Options are shuffled with a seed
made from the learner and the item, so the order stays the same when the page is reloaded.

Response formats (JSON sent by app/static/js/exercises.js):
  multiple_choice  {"choice": 2}                   original index of the option
  true_false       {"choice": "not_mentioned"}     "true" | "false" | "not_mentioned"
  gap_fill         {"gaps": {"1": "作为"}}
  matching         {"pairs": {"0": 3}}             left index -> index of the chosen meaning
  word_order       {"order": [2, 0, 1]}            original token indexes, in the learner's order
  sentence_order   {"order": [1, 0, 2]}
  select_word      {"choice": 3}                   index of the chosen token (sentence structure:
                                                   "click the main verb")
"""

import random
import re
import unicodedata

from .content import CLOSING, OPENING

TYPES = ("multiple_choice", "true_false", "gap_fill", "matching", "word_order", "sentence_order", "select_word")
GAP = re.compile(r"\{(\d+)\}")
TF_LABELS = {"true": "True", "false": "False", "not_mentioned": "Not mentioned"}

DEFAULT_PROMPTS = {
    "multiple_choice": "Choose the correct answer.",
    "true_false": "True, false or not mentioned?",
    "gap_fill": "Fill in the gaps.",
    "matching": "Match each item with its meaning.",
    "word_order": "Put the words in the right order.",
    "sentence_order": "Put the sentences in the right order.",
    "select_word": "Select the word.",
}


class BadResponse(ValueError):
    """The response doesn't fit the exercise (a broken or forged request)."""


# --- Finding exercises in a unit ------------------------------------------------------------

def unit_exercises(unit):
    """{id: exercise} for every marked exercise in the unit."""
    found = []
    vocab = unit.get("vocab", {})
    for vset in vocab.get("sets", []):
        found += vset.get("exercises", [])
    found += vocab.get("word_building", {}).get("exercises", [])
    for section in ("reading", "extensive"):
        for text in unit.get(section, {}).get("texts", []):
            found += text.get("pre_exercises", []) + text.get("exercises", [])
    for section in ("skill", "language"):
        for point in unit.get(section, {}).get("points", []):
            found += point.get("exercises", [])
    found += unit.get("selfcheck", {}).get("quiz", [])
    return {ex["id"]: ex for ex in found}


# --- What the page shows ---------------------------------------------------------------------

def _shuffle(n, seed, differ=True):
    """A shuffled list of range(n). With differ=True it isn't left in the original order."""
    order = list(range(n))
    rng = random.Random(seed)
    for _ in range(20):
        rng.shuffle(order)
        if not differ or n < 2 or order != sorted(order):
            break
    return order


def gap_parts(text):
    """'我“{1}，你' -> [("text", "我", "", ""), ("gap", "1", "“", "，"), ("text", "你", "", "")].
    Punctuation right before or after a gap goes with the gap (third and fourth items), so the
    page can keep it on the gap's line."""
    parts, pos = [], 0
    for m in GAP.finditer(text):
        before = text[pos:m.start()]
        lead = ""
        while before and before[-1] in OPENING:
            lead, before = before[-1] + lead, before[:-1]
        if before:
            parts.append(("text", before, "", ""))
        pos = m.end()
        tail = ""
        while pos < len(text) and text[pos] in CLOSING:
            tail += text[pos]
            pos += 1
        parts.append(("gap", m.group(1), lead, tail))
    if pos < len(text):
        parts.append(("text", text[pos:], "", ""))
    return parts


def view(ex, seed):
    """The exercise as the template needs it, without the answers."""
    kind = ex["type"]
    seed = f"{seed}:{ex['id']}"
    v = {"id": ex["id"], "type": kind, "prompt": ex.get("prompt") or {},
         "default_prompt": DEFAULT_PROMPTS[kind], "translation": ex.get("translation") or {}}
    if kind == "multiple_choice":
        v["options"] = [(i, ex["options"][i]) for i in _shuffle(len(ex["options"]), seed, differ=False)]
    elif kind == "true_false":
        v["statement"] = ex["statement"]
        v["choices"] = list(TF_LABELS.items())
    elif kind == "gap_fill":
        v["parts"] = gap_parts(ex["text"])
        bank = ex.get("word_bank") or []
        v["word_bank"] = [bank[i] for i in _shuffle(len(bank), seed, differ=False)]
    elif kind == "matching":
        pairs = ex["pairs"]
        v["left"] = [(i, p[0]) for i, p in enumerate(pairs)]
        v["right"] = [(i, pairs[i][1]) for i in _shuffle(len(pairs), seed)]
    elif kind == "word_order":
        tokens = ex["tokens"]
        right = {_norm("".join(o)) for o in [tokens] + (ex.get("alternatives") or [])}
        order = _shuffle(len(tokens), seed)
        for extra in range(20):  # don't start with a correct sentence
            if _norm("".join(tokens[i] for i in order)) not in right:
                break
            order = _shuffle(len(tokens), f"{seed}:{extra}")
        v["tokens"] = [(i, tokens[i]) for i in order]
    elif kind == "sentence_order":
        v["sentences"] = [(i, ex["sentences"][i]) for i in _shuffle(len(ex["sentences"]), seed)]
    elif kind == "select_word":
        v["tokens"] = list(enumerate(ex["tokens"]))   # in sentence order: the sentence must stay readable
        v["trad"] = ex.get("script") == "trad"
    return v


# --- Marking ---------------------------------------------------------------------------------

def _norm(text):
    """Typed answers are compared without punctuation, spaces or width differences."""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    return "".join(ch for ch in text if unicodedata.category(ch)[0] not in "PZC")


def _int(value, limit):
    try:
        i = int(value)
    except (TypeError, ValueError):
        raise BadResponse("not a number")
    if not 0 <= i < limit:
        raise BadResponse("out of range")
    return i


def _order(value, n):
    if not isinstance(value, list) or sorted(_int(i, n) for i in value) != list(range(n)):
        raise BadResponse("not a complete order")
    return [int(i) for i in value]


def mark(ex, response):
    """Mark a response. Returns {score 0–1, correct, parts {key: bool}, solution [str]}."""
    if not isinstance(response, dict):
        raise BadResponse("response must be an object")
    kind = ex["type"]
    parts = {}

    if kind == "multiple_choice":
        choice = _int(response.get("choice"), len(ex["options"]))
        parts[str(choice)] = choice == ex["answer"]
        score = float(choice == ex["answer"])
        solution = [ex["options"][ex["answer"]]]

    elif kind == "true_false":
        choice = response.get("choice")
        if choice not in TF_LABELS:
            raise BadResponse("unknown choice")
        answer = ex["answer"] if isinstance(ex["answer"], str) else str(ex["answer"]).lower()
        parts[choice] = choice == answer
        score = float(choice == answer)
        solution = [TF_LABELS[answer]]

    elif kind == "gap_fill":
        gaps = response.get("gaps")
        if not isinstance(gaps, dict):
            raise BadResponse("gaps missing")
        answers = {str(k): v if isinstance(v, list) else [v] for k, v in ex["answers"].items()}
        for key, accepted in answers.items():
            parts[key] = _norm(gaps.get(key, "")) in {_norm(a) for a in accepted}
        score = sum(parts.values()) / len(parts)
        text = ex["text"]
        solution = [GAP.sub(lambda m: answers[m.group(1)][0], text)]
        if any(len(a) > 1 for a in answers.values()):
            solution.append("Also accepted: " + "; ".join(
                f"gap {k}: {' / '.join(a[1:])}" for k, a in answers.items() if len(a) > 1))

    elif kind == "matching":
        pairs = response.get("pairs")
        if not isinstance(pairs, dict):
            raise BadResponse("pairs missing")
        n = len(ex["pairs"])
        for i in range(n):
            chosen = pairs.get(str(i))
            parts[str(i)] = chosen not in (None, "") and _int(chosen, n) == i
        score = sum(parts.values()) / n
        solution = [f"{a} – {b}" for a, b in ex["pairs"]]

    elif kind == "word_order":
        tokens = ex["tokens"]
        order = _order(response.get("order"), len(tokens))
        given = _norm("".join(tokens[i] for i in order))
        right = [tokens] + (ex.get("alternatives") or [])
        score = float(any(given == _norm("".join(r)) for r in right))
        solution = ["".join(r) for r in right]

    elif kind == "sentence_order":
        order = _order(response.get("order"), len(ex["sentences"]))
        for pos, i in enumerate(order):
            parts[str(pos)] = i == pos
        score = sum(parts.values()) / len(order)
        solution = list(ex["sentences"])

    elif kind == "select_word":
        tokens = ex["tokens"]
        choice = _int(response.get("choice"), len(tokens))
        answers = ex["answer"] if isinstance(ex["answer"], list) else [ex["answer"]]
        parts[str(choice)] = choice in answers
        score = float(choice in answers)
        solution = [" / ".join(tokens[a] for a in answers)]

    else:
        raise BadResponse(f"unknown exercise type {kind}")

    return {"score": round(score, 3), "correct": score == 1, "parts": parts, "solution": solution}
