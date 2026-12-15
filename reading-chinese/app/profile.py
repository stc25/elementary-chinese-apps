"""The diagnostic profile of the assessment unit: scores by reading skill and by unit, structure points
to revise, reading speed, and the learner's self-ratings against the course aims. Built from Progress
and ReadingSpeed rows (scores and times only); no learner text is involved.

Questions in the assessment carry tags: `focus` (one or more of the skills below), `units` and
optional `structures` (HSK codes or beyond-texts from language.yaml). Questions about a text written in
traditional characters also count towards "Traditional characters"."""

from . import content

REVISIT_BELOW = 0.7  # suggest revisiting a unit whose average score is lower than this
FOCUS = [("gist", "Reading for gist"), ("scanning", "Scanning for information"), ("detail", "Reading for detail"),
         ("words", "Words in context"), ("structure", "Sentence structure"), ("argument", "Following an argument"),
         ("written", "Formal written Chinese (书面语)"), ("traditional", "Traditional characters"),
         ("english", "English summary (AI feedback)")]


def _average(scores):
    return sum(scores) / len(scores) if scores else None


def _questions(unit):
    """[(exercise, text)] for every question on the assessment texts."""
    return [(ex, text) for section in content.TEXT_SECTIONS for text in unit.get(section, {}).get("texts", [])
            for ex in text.get("exercises", [])]


def build(n, unit, progress, rows_for_units, speeds=()):
    """progress: {item_id: Progress} for unit n. rows_for_units(units) -> Progress rows in those units.
    speeds: ReadingSpeed rows for unit n."""
    def best(item_id):
        p = progress.get(item_id)
        return p.score if p and p.score is not None else None

    questions = _questions(unit)
    tagged = {key: [] for key, _ in FOCUS}
    for ex, text in questions:
        for f in ex.get("focus", []):
            if f in tagged:
                tagged[f].append(ex["id"])
        if text.get("script") == "trad":
            tagged["traditional"].append(ex["id"])
    tagged["english"] = [t["id"] for t in unit.get("task", {}).get("tasks", [])]

    skills, skill_avg = [], {}
    for key, label in FOCUS:
        scores = [best(i) for i in tagged[key]]
        done = [s for s in scores if s is not None]
        skill_avg[key] = _average(done)
        if scores:
            skills.append({"key": key, "label": label, "done": len(done), "total": len(scores),
                           "average": skill_avg[key]})

    titles = {u["unit"]: u for u in content.list_units()}
    by_unit, misses = {}, {}
    for ex, _ in questions:
        score = best(ex["id"])
        if score is None:
            continue
        for u in ex.get("units", []):
            by_unit.setdefault(u, []).append(score)
        if score < 1:
            for code in ex.get("structures", []):
                misses[code] = misses.get(code, 0) + 1
    units = [{"unit": u, "title_zh": titles[u]["title_zh"], "title_en": titles[u]["title_en"],
              "questions": len(s), "average": _average(s), "revisit": _average(s) < REVISIT_BELOW}
             for u, s in sorted(by_unit.items()) if u in titles]

    taught = content.structure_points()
    structures = [{"code": c, "unit": taught[c][0], "title": taught[c][1], "misses": k}
                  for c, k in sorted(misses.items(), key=lambda x: (taught.get(x[0], (99,))[0], x[0]))
                  if c in taught]

    rated = set(unit.get("selfcheck", {}).get("ratings", []))
    aims = []
    for aim in unit["unit"].get("can_do", []):
        if aim["id"] not in rated:
            continue
        now = progress.get(aim["id"])
        earlier_ids = {}
        for u in aim.get("units", []):
            other = content.load_unit(u)
            if other:
                earlier_ids[u] = set(other.get("selfcheck", {}).get("ratings", []))
        earlier = [r.score for r in rows_for_units(list(earlier_ids))
                   if r.item_id in earlier_ids.get(r.unit, ()) and r.score is not None]
        measured = [skill_avg[s] for s in aim.get("skills", []) if skill_avg.get(s) is not None]
        aims.append({"id": aim["id"], "en": aim["en"], "units": aim.get("units", []),
                     "now": round(now.score * 4) if now and now.score is not None else None,
                     "earlier": round(_average(earlier) * 4, 1) if earlier else None,
                     "measured": _average(measured)})

    return {"skills": skills, "units": units, "structures": structures, "aims": aims,
            "speeds": [{"text_id": s.text_id, "cpm": s.cpm, "chars": s.chars, "seconds": s.seconds}
                       for s in speeds],
            "revisit_below": REVISIT_BELOW}
