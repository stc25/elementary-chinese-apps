from pathlib import Path

from flask import (abort, current_app, flash, g, jsonify, redirect, render_template, request,
                   send_from_directory, url_for)
from flask_login import current_user, login_required

from .. import content, dictionary, feedback, profile as diagnostic
from ..exercises import BadResponse, mark, unit_exercises, view
from ..extensions import db
from ..llm import LLMError
from ..models import Progress
from . import bp

# The parts of a unit, in order, as shown on the unit page. `endpoint` is None until that page exists.
UNIT_PARTS = [
    ("intro", "Introduction", "main.intro"),
    ("vocab", "Vocabulary", "main.vocab"),
    ("reading", "Reading", "main.reading"),
    ("extensive", "Extensive reading", "main.extensive"),
    ("listening", "Listening", "main.listening"),
    ("grammar", "Grammar", "main.grammar"),
    ("classical", "Classical corner", "main.classical"),
    ("writing", "Writing", "main.writing"),
    ("chat", "Discussion", "main.chat"),
    ("background", "Background", "main.background"),
    ("selfcheck", "Self-check", "main.selfcheck"),
    ("profile", "Your profile", "main.profile"),
]
# The assessment unit has no introduction page, vocabulary, grammar, classical corner or background; its
# self-check is the can-do review and it ends with the diagnostic profile.
ASSESSMENT_PARTS = {"reading", "listening", "writing", "chat", "selfcheck", "profile"}
RATINGS = [(1, "Not yet"), (2, "With a lot of help"), (3, "With a little help"), (4, "Confidently")]


def unit_parts(unit):
    """The parts this unit has, in order, as (key, label, endpoint)."""
    if content.is_assessment(unit):
        return [(k, "Can-do review" if k == "selfcheck" else label, ep)
                for k, label, ep in UNIT_PARTS if k in ASSESSMENT_PARTS]
    return [p for p in UNIT_PARTS if p[0] != "profile"]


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
        progress=progress_for(n), cast=content.cast(),
        exercise_view=lambda ex: view(ex, seed), **context)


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
    titles = {t["id"]: f'{t["title"]["zh"]} · {t["title"]["en"]}'
              for section in ("reading", "extensive", "listening") for t in u.get(section, {}).get("texts", [])}
    return render_part("vocab", n, u, sets=v.get("sets", []), recognition=v.get("recognition", []),
                       text_titles=titles)


@bp.route("/unit/<int:n>/reading")
@login_required
def reading(n):
    u = get_unit_or_404(n)
    return render_part("reading", n, u, texts=u.get("reading", {}).get("texts", []))


@bp.route("/unit/<int:n>/extensive")
@login_required
def extensive(n):
    u = get_unit_or_404(n)
    return render_part("extensive", n, u, texts=u.get("extensive", {}).get("texts", []))


@bp.route("/unit/<int:n>/gloss")
@login_required
def gloss(n):
    """Tap-to-gloss: the meaning of one word in a unit text. The unit's own explanation comes first,
    then CC-CEDICT."""
    u = get_unit_or_404(n)
    word = request.args.get("w", "")
    if not word or len(word) > 12 or not content.CJK.fullmatch(word):
        abort(400)
    entries = []
    own = content.unit_glossary(u).get(word)
    if own:
        entries.append({"pinyin": own["pinyin"], "meanings": [own["en"]], "source": own["source"]})
    for e in dictionary.lookup(word, limit=3 if own else 4):
        entries.append({"pinyin": e["pinyin"], "meanings": e["meanings"], "source": "CC-CEDICT"})
    return jsonify(word=word, trad=content.traditional(word), entries=entries)


@bp.route("/unit/<int:n>/listening")
@login_required
def listening(n):
    u = get_unit_or_404(n)
    return render_part("listening", n, u, texts=u.get("listening", {}).get("texts", []))


@bp.route("/unit/<int:n>/grammar")
@login_required
def grammar(n):
    u = get_unit_or_404(n)
    g = u.get("grammar", {})
    return render_part("grammar", n, u, points=g.get("points", []), reviews=g.get("reviews", []))


@bp.route("/unit/<int:n>/classical")
@login_required
def classical(n):
    u = get_unit_or_404(n)
    c = u.get("classical", {})
    return render_part("classical", n, u, items=c.get("items", []), exercises=c.get("exercises", []))


@bp.route("/unit/<int:n>/background")
@login_required
def background(n):
    u = get_unit_or_404(n)
    if not u.get("background"):
        abort(404)
    record(n, u["background"]["id"], None)
    return render_part("background", n, u, note=u["background"])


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

    return render_part("profile", n, u, report=diagnostic.build(n, u, progress_for(n), rows_for_units),
                       ratings=dict(RATINGS))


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


# --- Writing and conversation (LLM feedback). Learners' texts are never stored. ----------------

def find_or_404(items, item_id):
    for item in items:
        if item["id"] == item_id:
            return item
    abort(404)


def bad_request(message):
    return jsonify(error=message), 400


@bp.route("/unit/<int:n>/writing")
@login_required
def writing(n):
    u = get_unit_or_404(n)
    return render_part("writing", n, u, tasks=u.get("writing", {}).get("tasks", []),
                       max_text=feedback.MAX_TEXT)


@bp.route("/unit/<int:n>/writing/<task_id>/feedback", methods=["POST"])
@login_required
def writing_feedback(n, task_id):
    u = get_unit_or_404(n)
    task = find_or_404(u.get("writing", {}).get("tasks", []), task_id)
    text = str((request.get_json(silent=True) or {}).get("text", "")).strip()
    if feedback.count_chinese(text) < 10:
        return bad_request("Please write your text in Chinese first.")
    if len(text) > feedback.MAX_TEXT:
        return bad_request(f"Your text is too long (at most {feedback.MAX_TEXT} characters).")
    rubric = content.rubrics()[task["rubric"]]
    try:
        raw = feedback.client().chat_json(feedback.writing_messages(task, rubric, text),
                                          feedback.writing_schema(rubric))
    except LLMError as exc:
        return jsonify(error=str(exc)), 503
    result, score = feedback.clean(raw, rubric, text)
    record(n, task_id, score)
    model = task.get("model_answer", {}).get("zh", "")
    result["model_answer"] = [str(content.ruby(line)) for line in model.splitlines() if line.strip()]
    return jsonify(result)


@bp.route("/unit/<int:n>/chat")
@login_required
def chat(n):
    u = get_unit_or_404(n)
    return render_part("chat", n, u, roleplays=u.get("chat", {}).get("roleplays", []),
                       max_message=feedback.MAX_MESSAGE)


def chat_history(roleplay):
    """The conversation sent by the browser, checked. Raises ValueError if it doesn't fit."""
    history = (request.get_json(silent=True) or {}).get("messages")
    if not isinstance(history, list) or not history:
        raise ValueError("The conversation is empty.")
    limit = 2 * roleplay.get("max_turns", 12) + 2
    if len(history) > limit:
        raise ValueError("The conversation is too long.")
    clean = []
    for m in history:
        if not isinstance(m, dict) or m.get("role") not in ("learner", "character"):
            raise ValueError("The conversation couldn't be read.")
        text = str(m.get("text", "")).strip()
        if not text or len(text) > feedback.MAX_MESSAGE:
            raise ValueError(f"Each message must be 1–{feedback.MAX_MESSAGE} characters long.")
        clean.append({"role": m["role"], "text": text})
    return clean


@bp.route("/unit/<int:n>/chat/<rp_id>/reply", methods=["POST"])
@login_required
def chat_reply(n, rp_id):
    u = get_unit_or_404(n)
    rp = find_or_404(u.get("chat", {}).get("roleplays", []), rp_id)
    try:
        history = chat_history(rp)
    except ValueError as exc:
        return bad_request(str(exc))
    if history[-1]["role"] != "learner":
        return bad_request("It's your turn to write.")
    turns = sum(m["role"] == "learner" for m in history)
    finishing = turns >= rp.get("max_turns", 12)
    character = content.cast()[rp["character"]]
    messages = feedback.chat_messages(rp, character, history, "、".join(content.unit_words(u)), finishing)
    try:
        reply = str(feedback.client().chat_json(messages, feedback.REPLY_SCHEMA).get("reply", "")).strip()
    except LLMError as exc:
        return jsonify(error=str(exc)), 503
    if not reply:
        return jsonify(error="No reply came back. Please send your message again."), 503
    reply = reply[:feedback.MAX_MESSAGE]
    return jsonify(text=reply, html=str(content.ruby(reply)), turns=turns, finished=finishing)


@bp.route("/unit/<int:n>/chat/<rp_id>/feedback", methods=["POST"])
@login_required
def chat_feedback(n, rp_id):
    u = get_unit_or_404(n)
    rp = find_or_404(u.get("chat", {}).get("roleplays", []), rp_id)
    try:
        history = chat_history(rp)
    except ValueError as exc:
        return bad_request(str(exc))
    if sum(m["role"] == "learner" for m in history) < 2:
        return bad_request("Write at least two messages before asking for feedback.")
    rubric = content.rubrics()[rp["rubric"]]
    character = content.cast()[rp["character"]]
    learner_text = "\n".join(m["text"] for m in history if m["role"] == "learner")
    try:
        raw = feedback.client().chat_json(feedback.chat_feedback_messages(rp, character, rubric, history),
                                          feedback.chat_feedback_schema(rubric, rp))
    except LLMError as exc:
        return jsonify(error=str(exc)), 503
    result, score = feedback.clean(raw, rubric, learner_text, goals=rp.get("goals", []))
    record(n, rp_id, score)
    return jsonify(result)


@bp.route("/pinyin", methods=["POST"])
@login_required
def pinyin():
    """Chinese text with pinyin, for chat messages restored in the browser."""
    texts = (request.get_json(silent=True) or {}).get("texts")
    if not isinstance(texts, list) or len(texts) > 40:
        return bad_request("Expected a list of texts.")
    return jsonify(html=[str(content.ruby(str(t)[:feedback.MAX_MESSAGE])) for t in texts])


@bp.route("/unit/<int:n>/audio/<path:filename>")
@login_required
def audio(n, filename):
    """A recording from the unit's audio/ folder. Until the recordings exist, every file that is
    missing is served as one short placeholder sound (static/audio/placeholder.mp3)."""
    get_unit_or_404(n)
    folder = content.unit_dir(n) / "audio"
    path = (folder / filename).resolve()
    if not path.is_relative_to(folder.resolve()) or not filename.endswith(".mp3"):
        abort(404)
    if not path.is_file():
        return send_from_directory(Path(current_app.static_folder) / "audio", "placeholder.mp3")
    return send_from_directory(folder, filename)
