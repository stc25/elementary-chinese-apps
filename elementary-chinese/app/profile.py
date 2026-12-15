"""The diagnostic profile of the assessment unit: scores by skill and by unit, grammar points to revise,
and the learner's self-ratings against the course aims. Built from Progress rows (scores only); no
learner text is involved."""

from . import content

REVISIT_BELOW = 0.7  # suggest revisiting a unit whose average score is lower than this
SKILLS = [("reading", "Reading"), ("listening", "Listening"), ("writing", "Writing"),
          ("speaking", "Speaking (conversation)")]


def _average(scores):
    return sum(scores) / len(scores) if scores else None


def _items(unit):
    """{skill: [item]} where each item is a marked exercise, writing task or role-play."""
    items = {s: [] for s, _ in SKILLS}
    for skill in ("reading", "listening"):
        for text in unit.get(skill, {}).get("texts", []):
            items[skill] += text.get("exercises", [])
    items["writing"] = unit.get("writing", {}).get("tasks", [])
    items["speaking"] = unit.get("chat", {}).get("roleplays", [])
    return items


def build(n, unit, progress, rows_for_units):
    """progress: {item_id: Progress} for unit n. rows_for_units(units) -> Progress rows in those units."""
    def best(item_id):
        p = progress.get(item_id)
        return p.score if p and p.score is not None else None

    items = _items(unit)
    skills = []
    skill_avg = {}
    for key, label in SKILLS:
        scores = [best(i["id"]) for i in items[key]]
        done = [s for s in scores if s is not None]
        skill_avg[key] = _average(done)
        skills.append({"key": key, "label": label, "done": len(done), "total": len(scores),
                       "average": skill_avg[key]})

    # Reading and listening items are tagged with the units (and grammar points) they draw on.
    titles = {u["unit"]: u for u in content.list_units()}
    by_unit, grammar_misses = {}, {}
    for ex in items["reading"] + items["listening"]:
        score = best(ex["id"])
        if score is None:
            continue
        for u in ex.get("units", []):
            by_unit.setdefault(u, []).append(score)
        if score < 1:
            for code in ex.get("grammar", []):
                grammar_misses[code] = grammar_misses.get(code, 0) + 1
    units = [{"unit": u, "title_zh": titles[u]["title_zh"], "title_en": titles[u]["title_en"],
              "questions": len(s), "average": _average(s), "revisit": _average(s) < REVISIT_BELOW}
             for u, s in sorted(by_unit.items()) if u in titles]

    taught = content.grammar_points()
    grammar = [{"code": c, "unit": taught[c][0], "title": taught[c][1], "misses": k}
               for c, k in sorted(grammar_misses.items(), key=lambda x: (taught.get(x[0], (99,))[0], x[0]))
               if c in taught]

    # Course aims: the learner's rating now, their earlier self-check ratings in the related units,
    # and their scores in the related skills here.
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

    return {"skills": skills, "units": units, "grammar": grammar, "aims": aims,
            "revisit_below": REVISIT_BELOW}
