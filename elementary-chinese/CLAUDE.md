# Elementary Chinese — project brief

Web course in Mandarin for independent learners, CEFR A2 → B1, loosely aligned with the 2021 HSK standard
(《国际中文教育中文水平等级标准》) Levels 4–5. Copyright: Language Centre, University of Cambridge.

## Learners
Cambridge postgraduates and academics: highly motivated, academically capable, mostly preparing for
collaboration with a Chinese partner university, China-related research, or work in China. Some take
an in-class course in parallel.

## Course shape
- 15 units of about 10 hours each, plus 1 assessment unit.
- The assessment is purely formative: it helps the learner and has no pass mark or certificate.
- All four skills. Speaking is assessed on content and language only, never on pronunciation.
- Narrative: a Cambridge postdoc (Dr Alex Morgan 莫安) on a collaborative urban-development research project at
  the **fictional** 运河大学 (Grand Canal University) in **Hangzhou**. Never use a real university as the partner
  (钱塘大学 is a real university being set up, so it is excluded). Present urban renewal through community
  participation; avoid demolition and relocation disputes.
- Full syllabus, story arc and cast: [docs/course-plan.md](docs/course-plan.md).

## Unit template
1. Story episode (scene-setting)
2. Vocabulary, with spaced-repetition review
3. Reading
4. Listening
5. Grammar points with practice
6. Writing task with LLM feedback
7. Chatbot role-play with LLM feedback (text-based)
8. Culture note
9. Unit self-check

## Language decisions
- Assume about 1,000 known words at the start (roughly old HSK 3).
- **Loosely based on HSK, not an HSK preparation course.** The 2021 lists in `HSK/` (see `HSK/README.md`)
  guide the choice and level of vocabulary and grammar, mainly Bands 4–5. Complete coverage is not
  required, and going beyond the lists is fine when the story or learners' needs call for it.
  Bands 1–3 are used to estimate text difficulty. About 60 new words per unit (decided), ~900 in total.
- Simplified characters only. Pinyin can be toggled, is on by default, and is shown less in later units.
- Instructions and grammar explanations in English, moving towards Chinese instructions later on.
- Typed input with a pinyin keyboard only; no handwriting practice.

## Content and audio
- Content lives as YAML/JSON files in the repo and is reviewed by a competent speaker before release.
- Story episodes and listening texts (`ep.mp3`, `lN.mp3`) are **recordings** by real speakers.
  Vocabulary audio (`audio/vocab/`) is still text-to-speech. Keep the audio source swappable for each item.
- TTS: `tools/build_audio.py` generates audio in advance. It never overwrites or deletes an existing
  episode or listening file (a recording), even with `--force`: it makes TTS only for a text with no file
  yet and prints a reminder to re-record when a recorded text changes. It uses edge-tts + pydub (the same libraries as the
  separate **ZH_reader** utility in `ZH_reader/`, which is git-ignored and left untouched). The course
  script adds per-character speed and pitch, which ZH_reader doesn't support. Needs internet and ffmpeg.
  The live app never calls a TTS service. The generated MP3s are committed.
- Python environment: `.venv` (Python 3.12) from `requirements.txt`. Run tools with `.venv/bin/python`.
- Every character has a fixed voice in `content/cast.yaml`. Alex is female (她); Prof. Chen and Lin Xiao
  are male.

## LLM
- Ollama Cloud, model `kimi-k3` (chosen in December 2026 over GLM-5.4 and DeepSeek-V4.1-flash: fastest, and its
  corrections followed the rules best; Ollama Cloud offers no Qwen model). The local `qwen3.5:9b` still works for
  offline development but gives over-generous feedback.
- Ollama Cloud ignores the `format` JSON schema, so `OllamaClient.chat_json` also states the schema in the
  system message and unwraps JSON from code fences or prose.
- Items with fixed correct answers are marked in code. The LLM is used only for free-form writing
  and chatbot feedback. Ask it for structured (JSON) output.

## Users, data, hosting
- Sign-in: University of Cambridge SSO in production (`AUTH_PROVIDER=entra`: Microsoft Entra ID / OpenID Connect,
  `app/auth/sso.py`, optional allowlist with `flask allow`); local email-and-password accounts for development
  (`AUTH_PROVIDER=local`). See `deploy/README.md`, section 4.
- One role only: learners, each with their own dashboard. No tutor or admin dashboard.
- **No retention of student work beyond the current session**: essays and chat transcripts are never
  stored in the database. Only progress and scores are kept.
- Hosted on Language Centre servers. Up to ~100 accounts, 5–10 active at once.
  SQLite is enough to start, but keep the code PostgreSQL-ready.

## Look and feel
- Language Centre branding and logo files may be used.
- Restrained academic style suited to Cambridge staff and students.
- Desktop first, fully responsive, WCAG 2.2 AA.

## Syllabus data
- `content/syllabus.yaml` is the source of truth for each unit's vocabulary and grammar (HSK grammar codes
  such as 四18). After editing it, run `python3 tools/syllabus_report.py`, which checks it against `HSK/` and
  regenerates `docs/syllabus.md`. Never edit `docs/syllabus.md` by hand.
- A word is new in one unit only. Band 1–2 words count as known; Band 3 words may be listed as new.

## Unit content
- Format: `docs/content-format.md`. Each unit is a folder `content/units/unitNN/` with one YAML file per
  section. Shared files: `content/cast.yaml`, `names.yaml`, `rubrics.yaml`.
- Run `python3 tools/check_content.py [unit numbers]` after editing content. It checks structure, ids and
  answers, and flags words learners haven't met (Bands 1–3, earlier units' vocabulary, glosses and names
  count as known).
- Quote English text inside YAML `{…}` and `[…]`: unquoted commas silently break entries.
- Exercise ids must never change once learners use a unit (progress is stored against them).

## Web app
- Flask app in `app/` (factory in `app/__init__.py`, entry point `wsgi.py`). Blueprints: `auth` (sign-in)
  and `main` (course pages). Content is read from `content/` by `app/content.py`; never copied into the DB.
- **Front end: vanilla HTML, CSS and JavaScript only.** No frameworks, and no inline code in HTML: no
  `style=` attributes, `<style>` blocks, inline `<script>` or `on…=` handlers. Styles go in
  `app/static/css/`, scripts in `app/static/js/` (pass data through `data-*` attributes). The
  Content-Security-Policy header enforces this, and `tests/test_app.py` checks the templates.
- Sign-in goes through `app/auth/providers.py`; University SSO becomes another provider selected by
  `AUTH_PROVIDER`. The database stores only accounts and progress (`Progress.item_id` = content ids).
- Vocabulary review: spaced repetition (simplified SM-2) in `app/srs.py`, routes in `app/main/review.py`,
  state per learner and word in the `WordReview` table. Words join once the learner starts their unit,
  at most 20 new words a day.
- LLM calls go through `app/llm.py` (`OllamaClient`); settings come from env vars (see `.env.example`).
- Prompts for writing feedback, role-play replies and role-play feedback are in `app/feedback.py`, which
  also checks the model's JSON (scores clamped, corrections that don't quote the learner dropped).
  Learners' texts and chat histories are never stored: chat history lives in the browser tab
  (sessionStorage) and is sent whole with each message; only the score goes into `Progress`.
- Pinyin is added by the `zh` Jinja filter (`content.ruby`); the learner toggles it (saved in localStorage).
  Course-wide corrections to the automatic pinyin go in `content/pinyin.yaml` (e.g. 时差 shíchā, 得 děi).
  A 得 on its own is shown as the particle de (`content._fix_de`); 得 = děi always needs a phrase there.
  Erhua 儿 after another character is shown as r (`content._fix_er`), except in words like 女儿, 儿子.
  A 地 the segmenter leaves on its own is shown as the particle de (`content._fix_di`), except after
  块, 片, 亩, 各, 本, 外 (这块地, 各地).
- Each character is a `<ruby>` box (CSS `inline-table`, pinyin as a caption on top, so Chinese shares the
  English baseline). `content._keep_together` wraps punctuation with its neighbouring character in
  `span.zh-nb` so no line starts with ，。 or ends with “; gap-fill gaps do the same (`exercises.gap_parts`).
- Markdown fields (grammar explanations, culture notes, exercise explanations) go through the `rich`
  filter (`content.rich`), which adds pinyin to Chinese and marks ~~struck-out~~ examples as incorrect.
- Assessment unit (Unit 16, `assessment: true`): no vocab, grammar or culture; questions carry `units`
  (and optional `grammar`) tags; `app/profile.py` builds the diagnostic profile from scores only.
  See `docs/content-format.md`.
- Exercises are marked on the server (`app/exercises.py`); correct answers never go into the page.
  `static/js/exercises.js` posts the response to `/unit/<n>/check/<item_id>`, and the best score is
  saved in `Progress`. Option order is shuffled with a seed per learner and item, so it is stable.
- Hero images: web JPEGs (1600 px wide) in `app/static/img/hero/`, made with `sips` from the PNG
  originals in `branding/hero-originals/` (not in git). Each unit's `hero` field in `unit.yaml` names the file and gives the alt text.
- Branding: logos in `branding/`, copies in `app/static/img/`. Dark header (`#0d2b30`) for the white
  University wordmark; accent Cambridge blue `#8ee8d8`; links `#0a6b60`. Footer: © Language Centre.
- Commands:
  - `.venv/bin/flask --app wsgi run --debug --port 5050` (port 5000 is taken by macOS AirPlay)
  - `.venv/bin/python -m pytest`
  - `.venv/bin/flask --app wsgi llm-check` (test request to the configured Ollama model)

## Workflow
Build in small steps: course plan first, then the app skeleton, then one unit at a time.
