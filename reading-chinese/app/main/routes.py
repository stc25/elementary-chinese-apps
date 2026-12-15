from flask import abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .. import content, dictionary, feedback, profile as diagnostic
from ..exercises import BadResponse, mark, unit_exercises, view
from ..extensions import db
from ..llm import LLMError
from ..models import Progress, ReadingSpeed
from . import bp

# The parts of a unit, in order, as shown on the unit page. `endpoint` is None until that page exists.
UNIT_PARTS = [
    ("intro", "Overview", "main.intro"),
    ("vocab", "Vocabulary", "main.vocab"),
    ("skill", "Reading skill", "main.skill"),
    ("reading", "Texts", "main.reading"),
    ("language", "Language and structure", "main.language"),
    ("task", "English task", "main.task"),
    ("tutor", "Text tutor", "main.tutor"),
    ("extensive", "Extensive reading", "main.extensive"),
    ("selfcheck", "Self-check", "main.selfcheck"),
    ("profile", "Your profile", "main.profile"),
]
# The assessment unit has no overview page, vocabulary, skill, language section or tutor; its
# extensive reading is the timed text, its self-check is the can-do review and it ends with the profile.
ASSESSMENT_PARTS = {"reading", "extensive", "task", "selfcheck", "profile"}
RATINGS = [(1, "Not yet"), (2, "With a lot of help"), (3, "With a little help"), (4, "Confidently")]


def unit_parts(unit):
    """The parts this unit has, in order, as (key, label, endpoint)."""
    if content.is_assessment(unit):
        return [(k, "Can-do review" if k == "selfcheck" else label, ep)
                for k, label, ep in UNIT_PARTS if k in ASSESSMENT_PARTS]
    return [p for p in UNIT_PARTS if p[0] != "profile" and (p[0] in ("intro", "selfcheck") or unit.get(p[0]))]


def get_unit_or_404(n):
    unit = content.load_unit(n)
    if unit is None:
        abort(404)
    return unit


def progress_for(n):
    """{item_id: Progress} for the current learner in unit n."""
    return {p.item_id: p for p in Progress.query.filter_by(user_id=current_user.id, unit=n)}


def record(n, item_id, score):
    """Save an attempt, keeping the learner's best score."""
    p = Progress.query.filter_by(user_id=current_user.id, unit=n, item_id=item_id).first()
    if p is None:
        p = Progress(user_id=current_user.id, unit=n, item_id=item_id, score=score, attempts=1)
        db.session.add(p)
    else:
        p.attempts = (p.attempts or 0) + 1
        if score is not None:
            p.score = max(p.score or 0, score)
    db.session.commit()
    return p


def render_part(key, n, unit, **context):
    """Render a unit part page, with the links to the previous and next parts."""
    available = [(k, label, ep) for k, label, ep in unit_parts(unit) if ep]
    keys = [k for k, _, _ in available]
    if key not in keys:
        abort(404)
    i = keys.index(key)
    seed = f"{current_user.id}:{n}"
    g.gloss_words = set(content.unit_glossary(unit))   # kept whole when texts are split into words
    return render_template(
        f"main/{key}.html", n=n, unit=unit, part_label=available[i][1],
        prev_part=available[i - 1] if i > 0 else None,
        next_part=available[i + 1] if i + 1 < len(available) else None,
        progress=progress_for(n), exercise_view=lambda ex: view(ex, seed), **context)


@bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    # Show the sign-in page right here, so the address bar stays on the bare course URL.
    from ..auth.routes import login
    return login()


@bp.route("/dashboard")
@login_required
def dashboard():
    units = content.list_units()
    for u in units:
        u["percent"] = 0
        if u["available"]:
            ids = content.item_ids(content.load_unit(u["unit"]))
            done = set(progress_for(u["unit"]))
            u["percent"] = round(100 * len(done & set(ids)) / len(ids)) if ids else 0
    from .review import review_summary
    return render_template("main/dashboard.html", units=units, review=review_summary())


@bp.route("/unit/<int:n>")
@login_required
def unit(n):
    u = get_unit_or_404(n)
    done = set(progress_for(n))
    counts = {k: (len(done & set(ids)), len(ids)) for k, ids in content.part_item_ids(u).items()}
    return render_template("main/unit.html", n=n, unit=u, parts=unit_parts(u), counts=counts,
                           assessment=content.is_assessment(u))


@bp.route("/unit/<int:n>/intro")
@login_required
def intro(n):
    u = get_unit_or_404(n)
    if content.is_assessment(u):
        abort(404)
    record(n, u["unit"]["intro"]["id"], None)
    return render_part("intro", n, u, intro=u["unit"]["intro"])


@bp.route("/unit/<int:n>/vocab")
@login_required
def vocab(n):
    u = get_unit_or_404(n)
    v = u.get("vocab", {})
    titles = {t["id"]: f'{t["title"]["zh"]} · {t["title"]["en"]}' for t in content.unit_texts(u).values()}
    return render_part("vocab", n, u, sets=v.get("sets", []), theme=v.get("theme", []),
                       word_building=v.get("word_building", {}), text_titles=titles)


@bp.route("/unit/<int:n>/skill")
@login_required
def skill(n):
    u = get_unit_or_404(n)
    return render_part("skill", n, u, points=u.get("skill", {}).get("points", []))


@bp.route("/unit/<int:n>/reading")
@login_required
def reading(n):
    u = get_unit_or_404(n)
    return render_part("reading", n, u, texts=u.get("reading", {}).get("texts", []))


@bp.route("/unit/<int:n>/language")
@login_required
def language(n):
    u = get_unit_or_404(n)
    lang = u.get("language", {})
    return render_part("language", n, u, points=lang.get("points", []), reviews=lang.get("reviews", []))


@bp.route("/unit/<int:n>/extensive")
@login_required
def extensive(n):
    u = get_unit_or_404(n)
    texts = u.get("extensive", {}).get("texts", [])
    speeds = {r.text_id: r for r in ReadingSpeed.query.filter_by(user_id=current_user.id, unit=n)}
    return render_part("extensive", n, u, texts=texts, speeds=speeds,
                       lengths={t["id"]: content.count_chars(t) for t in texts})


@bp.route("/unit/<int:n>/speed/<text_id>", methods=["POST"])
@login_required
def speed(n, text_id):
    """Save a reading time for a timed text. Only the time and the speed are stored."""
    u = get_unit_or_404(n)
    text = find_or_404(u.get("extensive", {}).get("texts", []), text_id)
    seconds = (request.get_json(silent=True) or {}).get("seconds")
    if not isinstance(seconds, (int, float)) or not 10 <= seconds <= 4 * 3600:
        return bad_request("The reading time couldn't be read.")
    chars = content.count_chars(text)
    cpm = round(chars * 60 / seconds)
    row = ReadingSpeed.query.filter_by(user_id=current_user.id, unit=n, text_id=text_id).first()
    if row is None:
        row = ReadingSpeed(user_id=current_user.id, unit=n, text_id=text_id)
        db.session.add(row)
    row.chars, row.seconds, row.cpm = chars, int(seconds), cpm
    db.session.commit()
    return jsonify(cpm=cpm, chars=chars, seconds=int(seconds))


def gloss_json(word, unit=None):
    """Tap-to-gloss: the meaning of one word (simplified). The unit's own explanation comes first,
    then CC-CEDICT."""
    if not word or len(word) > 12 or not content.CJK.fullmatch(word):
        abort(400)
    entries = []
    own = content.unit_glossary(unit).get(word) if unit else None
    if own:
        entries.append({"pinyin": own["pinyin"], "meanings": [own["en"]], "source": own["source"]})
    for e in dictionary.lookup(word, limit=3 if own else 4):
        if own and e["meanings"] == [own["en"]] and e["pinyin"].replace(" ", "") == own["pinyin"].replace(" ", ""):
            continue                     # the dictionary says the same as the unit
        entries.append({"pinyin": e["pinyin"], "meanings": e["meanings"], "source": "CC-CEDICT"})
    return jsonify(word=word, trad=content.traditional(word), entries=entries)


@bp.route("/unit/<int:n>/gloss")
@login_required
def gloss(n):
    return gloss_json(request.args.get("w", ""), get_unit_or_404(n))


@bp.route("/gloss")
@login_required
def gloss_any():
    """Tap-to-gloss outside the units (My text): CC-CEDICT only."""
    return gloss_json(request.args.get("w", ""))


@bp.route("/unit/<int:n>/self-check", methods=["GET", "POST"])
@login_required
def selfcheck(n):
    u = get_unit_or_404(n)
    sc = u.get("selfcheck", {})
    can_do = {c["id"]: c for c in u["unit"].get("can_do", [])}
    rated = [can_do[i] for i in sc.get("ratings", []) if i in can_do]
    if request.method == "POST":
        # Self-ratings are stored as progress rows (score = rating / 4); they don't count towards
        # the unit's completion.
        for c in rated:
            value = request.form.get(f"rating-{c['id']}", type=int)
            if value in dict(RATINGS):
                p = record(n, c["id"], None)
                p.score = value / 4
        db.session.commit()
        flash("Your ratings have been saved.", "success")
        return redirect(url_for("main.selfcheck", n=n))
    return render_part("selfcheck", n, u, rated=rated, quiz=sc.get("quiz", []), ratings=RATINGS)


@bp.route("/unit/<int:n>/profile")
@login_required
def profile(n):
    u = get_unit_or_404(n)
    if not content.is_assessment(u):
        abort(404)

    def rows_for_units(units):
        return Progress.query.filter(Progress.user_id == current_user.id, Progress.unit.in_(units)).all()

    speeds = ReadingSpeed.query.filter_by(user_id=current_user.id, unit=n).all()
    return render_part("profile", n, u, report=diagnostic.build(n, u, progress_for(n), rows_for_units, speeds),
                       ratings=dict(RATINGS), texts=content.unit_texts(u))


@bp.route("/unit/<int:n>/check/<item_id>", methods=["POST"])
@login_required
def check(n, item_id):
    u = get_unit_or_404(n)
    ex = unit_exercises(u).get(item_id)
    if ex is None:
        abort(404)
    try:
        result = mark(ex, (request.get_json(silent=True) or {}).get("response"))
    except BadResponse as exc:
        return jsonify(error=str(exc)), 400
    p = record(n, item_id, result["score"])
    result["best"] = p.score
    result["explanation"] = str(content.bilingual(ex.get("explanation")))
    return jsonify(result)


# --- English tasks, the text tutor and My text (LLM). Learners' texts are never stored. ----------

def find_or_404(items, item_id):
    for item in items:
        if item["id"] == item_id:
            return item
    abort(404)


def bad_request(message):
    return jsonify(error=message), 400


def text_for(u, ref):
    text = content.unit_texts(u).get(ref)
    if text is None:
        abort(404)
    return text


@bp.route("/unit/<int:n>/task")
@login_required
def task(n):
    u = get_unit_or_404(n)
    tasks = u.get("task", {}).get("tasks", [])
    return render_part("task", n, u, tasks=tasks, texts=content.unit_texts(u),
                       text_parts={t["id"]: part_of(u, t["id"]) for t in content.unit_texts(u).values()},
                       max_answer=feedback.MAX_ANSWER)


def part_of(u, text_id):
    """The endpoint of the unit part that shows a text."""
    return "main.extensive" if any(t["id"] == text_id for t in u.get("extensive", {}).get("texts", [])) \
        else "main.reading"


@bp.route("/unit/<int:n>/task/<task_id>/feedback", methods=["POST"])
@login_required
def task_feedback(n, task_id):
    u = get_unit_or_404(n)
    t = find_or_404(u.get("task", {}).get("tasks", []), task_id)
    answer = str((request.get_json(silent=True) or {}).get("text", "")).strip()
    if feedback.count_words(answer) < 10:
        return bad_request("Please write your answer first (in English).")
    if len(answer) > feedback.MAX_ANSWER:
        return bad_request(f"Your answer is too long (at most {feedback.MAX_ANSWER} characters).")
    rubric = content.rubrics()[t["rubric"]]
    text = text_for(u, t["text"])
    try:
        raw = feedback.client().chat_json(feedback.task_messages(t, text, rubric, answer),
                                          feedback.task_schema(rubric, t))
    except LLMError as exc:
        return jsonify(error=str(exc)), 503
    result, score = feedback.clean(raw, rubric, answer, goals=t.get("key_points", []))
    record(n, task_id, score)
    result["model_answer"] = str(content.rich(t.get("model_answer", {}).get("en", "")))
    return jsonify(result)


@bp.route("/unit/<int:n>/tutor")
@login_required
def tutor(n):
    u = get_unit_or_404(n)
    return render_part("tutor", n, u, sessions=u.get("tutor", {}).get("sessions", []),
                       texts=content.unit_texts(u), max_message=feedback.MAX_MESSAGE)


def chat_history(session):
    """The conversation sent by the browser, checked. Raises ValueError if it doesn't fit."""
    history = (request.get_json(silent=True) or {}).get("messages")
    if not isinstance(history, list) or not history:
        raise ValueError("The conversation is empty.")
    limit = 2 * session.get("max_turns", 12) + 2
    if len(history) > limit:
        raise ValueError("The conversation is too long.")
    clean = []
    for m in history:
        if not isinstance(m, dict) or m.get("role") not in ("learner", "tutor"):
            raise ValueError("The conversation couldn't be read.")
        text = str(m.get("text", "")).strip()
        if not text or len(text) > feedback.MAX_MESSAGE * 2:
            raise ValueError(f"Each message must be 1–{feedback.MAX_MESSAGE} characters long.")
        clean.append({"role": m["role"], "text": text})
    return clean


@bp.route("/unit/<int:n>/tutor/<session_id>/reply", methods=["POST"])
@login_required
def tutor_reply(n, session_id):
    u = get_unit_or_404(n)
    s = find_or_404(u.get("tutor", {}).get("sessions", []), session_id)
    try:
        history = chat_history(s)
    except ValueError as exc:
        return bad_request(str(exc))
    if history[-1]["role"] != "learner":
        return bad_request("It's your turn to write.")
    turns = sum(m["role"] == "learner" for m in history)
    finishing = turns >= s.get("max_turns", 12)
    messages = feedback.tutor_messages(s, text_for(u, s["text"]), history, finishing)
    try:
        reply = str(feedback.client().chat_json(messages, feedback.REPLY_SCHEMA).get("reply", "")).strip()
    except LLMError as exc:
        return jsonify(error=str(exc)), 503
    if not reply:
        return jsonify(error="No reply came back. Please send your message again."), 503
    reply = reply[:feedback.MAX_MESSAGE * 2]
    return jsonify(text=reply, html=str(content.mixed(reply)), turns=turns, finished=finishing)


@bp.route("/unit/<int:n>/tutor/<session_id>/feedback", methods=["POST"])
@login_required
def tutor_feedback(n, session_id):
    u = get_unit_or_404(n)
    s = find_or_404(u.get("tutor", {}).get("sessions", []), session_id)
    try:
        history = chat_history(s)
    except ValueError as exc:
        return bad_request(str(exc))
    if sum(m["role"] == "learner" for m in history) < 2:
        return bad_request("Answer at least two questions before asking for feedback.")
    rubric = content.rubrics()[s["rubric"]]
    learner_text = "\n".join(m["text"] for m in history if m["role"] == "learner")
    try:
        raw = feedback.client().chat_json(
            feedback.tutor_feedback_messages(s, text_for(u, s["text"]), rubric, history),
            feedback.tutor_feedback_schema(rubric, s))
    except LLMError as exc:
        return jsonify(error=str(exc)), 503
    result, score = feedback.clean(raw, rubric, learner_text, goals=s.get("goals", []))
    record(n, session_id, score)
    return jsonify(result)


@bp.route("/render", methods=["POST"])
@login_required
def render_messages():
    """Tutor messages with pinyin, for a conversation restored in the browser."""
    texts = (request.get_json(silent=True) or {}).get("texts")
    if not isinstance(texts, list) or len(texts) > 40:
        return bad_request("Expected a list of texts.")
    return jsonify(html=[str(content.mixed(str(t)[:feedback.MAX_MESSAGE * 2])) for t in texts])


# --- My text: a text from the learner's own research -------------------------------------------

def my_text_from_request():
    text = str((request.get_json(silent=True) or {}).get("text", "")).strip()
    if feedback.count_chinese(text) < 5:
        raise ValueError("Paste a Chinese text first.")
    if len(text) > feedback.MAX_TEXT:
        raise ValueError(f"The text is too long: at most {feedback.MAX_TEXT} characters.")
    return text


@bp.route("/my-text")
@login_required
def my_text():
    return render_template("main/my_text.html", max_text=feedback.MAX_TEXT, max_question=feedback.MAX_QUESTION)


@bp.route("/my-text/show", methods=["POST"])
@login_required
def my_text_show():
    """The pasted text with pinyin and tap-to-gloss. Nothing is stored."""
    try:
        text = my_text_from_request()
    except ValueError as exc:
        return bad_request(str(exc))
    trad = content.is_traditional(text)
    lines = [str(content.ruby(line.strip(), words=True, trad=trad)) for line in text.splitlines() if line.strip()]
    return jsonify(lines=lines, trad=trad)


@bp.route("/my-text/ask", methods=["POST"])
@login_required
def my_text_ask():
    try:
        text = my_text_from_request()
    except ValueError as exc:
        return bad_request(str(exc))
    question = str((request.get_json(silent=True) or {}).get("question", "")).strip()
    if not question:
        return bad_request("Write your question first.")
    if len(question) > feedback.MAX_QUESTION:
        return bad_request(f"Your question is too long (at most {feedback.MAX_QUESTION} characters).")
    try:
        reply = str(feedback.client().chat_json(feedback.my_text_messages(text, question),
                                                feedback.REPLY_SCHEMA).get("reply", "")).strip()
    except LLMError as exc:
        return jsonify(error=str(exc)), 503
    if not reply:
        return jsonify(error="No answer came back. Please ask again."), 503
    return jsonify(html=str(content.mixed(reply[:3000])))
