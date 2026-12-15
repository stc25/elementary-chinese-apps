# Reading Chinese — project brief

Web course for independent learners who need to read Chinese quickly, mostly for research. Starts at
CEFR A2 (about old HSK 3) and ends near B2 in reading. Loosely aligned with the 2021 HSK standard
(《国际中文教育中文水平等级标准》). Copyright: Language Centre, University of Cambridge.

Third course in the series, after *Elementary Chinese* (`../General`) and *Chinese Culture and Society*
(`../Cultural`). It stands on its own: it assumes neither course, and the app will run independently
(own repository, database, accounts, cookies, port 5052). The code will be copied from `../Cultural`;
never import from or write to the other two folders.

## Learners
Cambridge postgraduates and academics in a broad spread of fields (humanities, social sciences,
science and medicine) who need Chinese for reading. Highly motivated and academically capable.

## Course shape
- 15 units of about 10 hours each, plus 1 formative assessment unit (no pass mark, no certificate).
- **Reading only.** No listening, no audio, no speaking. Answers are in English, quoting Chinese where
  needed; the LLM gives feedback on free English answers (summaries, gist translations, reading notes).
- No narrative. Each unit pairs a genre, a theme and a reading skill. Unit 1 includes slogan banners
  (标语、横幅).
- Running strands: word building, characters, formal written language (书面语), reading strategies.
- Full plan: [docs/course-plan.md](docs/course-plan.md).

## Language decisions
- About 1,000 known words at the start. About 100 new words per unit (~60 core words in spaced
  repetition, ~40 theme words glossed in the texts), ~1,500 in total.
- **Loosely based on HSK, not an HSK preparation course.** Lists in `HSK/` (see `HSK/README.md`): core
  words mainly from Bands 4–6, theme words up to Bands 7–9; going beyond the lists is fine.
- Simplified characters in Units 1–7. Traditional characters are taught in Unit 8; from then on some
  texts are in traditional characters (mainly real Taiwan and Hong Kong texts) with a switch to simplified.
- Pinyin off by default, shown on demand. Tap-to-gloss with CC-CEDICT (CC BY-SA 4.0).
- Instructions and explanations in English.

## Syllabus
- `content/syllabus.yaml` is the source of truth for each unit's core words (`core`, `beyond_core`), theme
  words (`theme`, `beyond_theme`), structure points (`structures`, HSK codes such as 四36 or `beyond`) and
  word-building morphemes. After editing it, run `python3 tools/syllabus_report.py`, which checks it
  against `HSK/` and regenerates `docs/syllabus.md`. Never edit `docs/syllabus.md` by hand.
- A word is new in one place only. Band 1–2 words count as known; Band 3 words may be listed.

## Texts and copyright
Course-written texts first. PRC and Taiwan laws and official documents are not protected by copyright and
may be used as they are; Hong Kong government texts are. Openly licensed texts (CC BY, CC BY-SA) are
adapted with attribution. Public-domain authors: died before 1956 (UK rule). Contested topics are treated
in a balanced way, with views attributed.

## Unit content
- Format: `docs/content-format.md`. Each unit is a folder `content/units/unitNN/` with one YAML file per
  section (unit, vocab, skill, reading, language, task, tutor, extensive, selfcheck). Shared files:
  `content/rubrics.yaml`, `pinyin.yaml`, `traditional.yaml`.
- Run `.venv/bin/python tools/check_content.py [unit numbers]` after editing content. It checks structure,
  ids and answers, and flags words learners haven't met (traditional texts in their simplified form).
- Quote English text inside YAML `{…}` and `[…]`: unquoted commas silently break entries.
- Exercise ids must never change once learners use a unit (progress is stored against them).

## Web app
- Flask app in `app/`, adapted from `../Cultural` but independent of it (own database `instance/reading.db`,
  cookies `rc_session`/`rc_remember`, localStorage keys `rc-…`). Blueprints `auth` and `main`; content is
  read from `content/` by `app/content.py` and never copied into the database.
- **Vanilla HTML, CSS and JavaScript only; no inline code in HTML** (no `style=`, `<style>`, inline
  `<script>` or `on…=`). Styles in `app/static/css/`, scripts in `app/static/js/`, data via `data-*`.
  The CSP header enforces this and `tests/test_app.py` checks the templates.
- Characters: every page carries both forms (`span.zh-s`/`span.zh-t`). Texts marked `script: trad` are
  converted to simplified with OpenCC `t2s` (character by character); simplified text to traditional
  with `s2tw` plus `content/traditional.yaml`. The header select sets html class `script-simp`,
  `script-trad` or none (as written: `.as-trad` sections show traditional). Pinyin comes from the
  simplified form; it is off by default and toggled by the learner.
- Tap-to-gloss on every text word: the unit's own meanings first (`content.unit_glossary`), then CC-CEDICT
  (`data/cedict/`). "My text" (`/my-text`) does the same for a pasted text, which is never stored.
  Words are split by `content.segment`: the lowest-cost split, preferring the unit's own words, then HSK
  words (`HSK/`), then other CC-CEDICT words (traditional texts are split in their simplified form).
  Course-wide corrections (extra words, fixed splits) go in `content/segmentation.yaml`.
- Charts and tables in texts: a text line can be a `figure` (bar, line, parts, table; see
  `docs/content-format.md`). `app/figures.py` checks them and turns them into plain lines (no app imports,
  so the checker loads it on its own); `app/charts.py` draws the SVG and the `figure` macro adds the
  Chinese as HTML with pinyin. Series colours are a validated 3-slot palette in `main.css`; one y axis
  only (two measures → two charts); every chart has `<title>` tooltips and its figures as a table.
- Exercises are marked on the server (`app/exercises.py`), answers never go into the page; types include
  `select_word` for sentence structure. Reading speed on extensive texts is saved in `ReadingSpeed`.
- LLM: Ollama Cloud `kimi-k3` through `app/llm.py` (`OllamaClient.chat_json`). Prompts in
  `app/feedback.py`: English-task feedback (understanding, not English), text-tutor replies and feedback,
  and "My text" questions. Only scores are stored.
- Assessment unit (Unit 16): questions carry `focus`, `units` and optional `structures` tags;
  `app/profile.py` builds the diagnostic profile from scores and reading speeds.
- Commands:
  - `.venv/bin/flask --app wsgi run --debug --port 5052` (5050 and 5051 are the other two courses)
  - `CONTENT_DIR=tests/fixtures/content .venv/bin/flask --app wsgi run --debug --port 5053` (test units)
  - `.venv/bin/python -m pytest`
  - `.venv/bin/flask --app wsgi llm-check`

## Security and data
- Never commit `.env` or print the Ollama API key.
- No retention of learner work beyond the session: only progress, scores and reading speeds are stored.
  Texts pasted into "My text" live only in the browser tab.

## Workflow
Build in small steps: course plan first (agreed 10 December 2026), then the syllabus, then the app (copied
from `../Cultural`), then one unit at a time.
