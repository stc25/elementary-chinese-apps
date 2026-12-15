"""Vocabulary review with spaced repetition.

Words join the review once the learner has started their unit (any progress in it), at most
srs.NEW_PER_DAY new words a day. Only the schedule for each word is stored.
"""

from datetime import date

from flask import abort, jsonify, render_template, request, url_for
from flask_login import current_user, login_required

from .. import content, srs
from ..extensions import db
from ..models import Progress, WordReview
from . import bp

TRAD_FROM_UNIT = 8   # from this unit on, cards also show the traditional form of the word


def started_units():
    rows = db.session.query(Progress.unit).filter_by(user_id=current_user.id).distinct()
    return sorted(r[0] for r in rows)


def course_words(units):
    """[(unit, word entry)] for the given units, in course order."""
    out = []
    for n in units:
        unit = content.load_unit(n)
        for vset in (unit or {}).get("vocab", {}).get("sets", []):
            out += [(n, w) for w in vset.get("words", [])]
    return out


def queue(only_unit=None, today=None):
    """The cards for a session: due words first (oldest first), then new words."""
    today = today or date.today()
    units = started_units()
    if only_unit is not None:
        units = [only_unit] if content.load_unit(only_unit) else []
    words = course_words(units)
    entries = {w["word"]: (n, w) for n, w in words}
    states = {r.word: r for r in WordReview.query.filter_by(user_id=current_user.id)}

    due = sorted((r for r in states.values() if r.due <= today and r.word in entries),
                 key=lambda r: (r.due, r.id))
    cards = [(entries[r.word], r) for r in due]

    introduced_today = sum(r.first_seen == today for r in states.values())
    room = max(0, srs.NEW_PER_DAY - introduced_today)
    new = [(n, w) for n, w in words if w["word"] not in states][:room]
    cards += [(entry, None) for entry in new]
    return cards[:srs.SESSION_SIZE], len(new)


def card_json(n, w, state):
    reps, interval, ease = (state.reps, state.interval, state.ease) if state else (0, 0, srs.START_EASE)
    example = w.get("example") or {}
    trad = content.traditional(w["word"]) if n >= TRAD_FROM_UNIT else w["word"]
    return {
        "unit": n, "word": w["word"], "trad": trad if trad != w["word"] else "",
        "pinyin": w["pinyin"], "pos": w.get("pos", ""), "en": w["en"],
        "example_html": str(content.ruby(example.get("zh", ""))) if example.get("zh") else "",
        "example_en": example.get("en", ""),
        "new": state is None, "previews": srs.previews(reps, interval, ease),
    }


@bp.route("/review")
@login_required
def review():
    only = request.args.get("unit", type=int)
    return render_template("main/review.html", only_unit=only,
                           cards_url=url_for("main.review_cards", unit=only) if only else url_for("main.review_cards"))


@bp.route("/review/cards")
@login_required
def review_cards():
    only = request.args.get("unit", type=int)
    cards, _ = queue(only)
    message = ""
    if not cards:
        units = [only] if only else started_units()
        words = {w["word"] for _, w in course_words(units)}
        seen = {r.word for r in WordReview.query.filter_by(user_id=current_user.id)}
        if not words:
            message = "Words from a unit join your review once you start the unit."
        elif words - seen:
            message = (f"You have met today's {srs.NEW_PER_DAY} new words and nothing else is due. "
                       "More new words tomorrow.")
        else:
            message = "Nothing is due at the moment. Come back tomorrow."
    return jsonify(cards=[card_json(n, w, state) for (n, w), state in cards],
                   grade_url=url_for("main.review_grade"), message=message)


@bp.route("/review/grade", methods=["POST"])
@login_required
def review_grade():
    data = request.get_json(silent=True) or {}
    word, grade = str(data.get("word", "")), data.get("grade")
    if grade not in srs.GRADES:
        return jsonify(error="Unknown grade."), 400
    known = {w["word"]: n for n, w in course_words([u["unit"] for u in content.list_units() if u["available"]])}
    if word not in known:
        abort(404)
    today = date.today()
    state = WordReview.query.filter_by(user_id=current_user.id, word=word).first()
    if state is None:
        state = WordReview(user_id=current_user.id, unit=known[word], word=word, reps=0, interval=0,
                           ease=srs.START_EASE, lapses=0, due=today, first_seen=today)
        db.session.add(state)
    if grade == "again" and state.reps > 0:
        state.lapses += 1
    state.reps, state.interval, state.ease = srs.schedule(state.reps, state.interval, state.ease, grade)
    state.due = srs.due_date(state.interval, today)
    db.session.commit()
    return jsonify(word=word, interval=state.interval, due=state.due.isoformat(), again=state.interval == 0)


def review_summary(today=None):
    """Counts for the dashboard: words due now, new words waiting, words being learned."""
    today = today or date.today()
    states = WordReview.query.filter_by(user_id=current_user.id).all()
    cards, new = queue(today=today)
    return {"due": len(cards) - new, "new": new, "learning": len(states)}
