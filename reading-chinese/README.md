# Reading Chinese

A web-based course for researchers and students who need to read Chinese quickly, mostly for their
research: CEFR A2 (about old HSK 3) towards B2 reading, in 15 units plus a formative assessment unit.
Reading only: there is no listening or speaking, and learners write in English (with Chinese quotes)
to show what they have understood. Traditional characters are introduced in the second half of the
course. Loosely aligned with the 2021 HSK standard. © Language Centre, University of Cambridge.

The course plan is in [docs/course-plan.md](docs/course-plan.md), the syllabus in
[docs/syllabus.md](docs/syllabus.md) (generated from `content/syllabus.yaml`) and the content format in
[docs/content-format.md](docs/content-format.md).

## Each unit

Overview, vocabulary (core words with spaced-repetition review, theme words and word building), reading
skill, texts, language and structure, English task (LLM feedback), text tutor (LLM), extensive reading
(timed, for reading speed) and self-check. Every Chinese word can be tapped for a gloss. Learners can
also paste their own text under **My text** to read it with pinyin and glosses; it is never stored.

## Running it

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # then add your Ollama Cloud API key
.venv/bin/flask --app wsgi run --debug --port 5052
```

Then open http://localhost:5052 and create an account (accounts are separate from the other courses).

To try the app with the small test units instead of the course content:

```bash
CONTENT_DIR=tests/fixtures/content .venv/bin/flask --app wsgi run --debug --port 5053
```

## Checks

```bash
.venv/bin/python -m pytest
.venv/bin/python tools/check_content.py
.venv/bin/python tools/syllabus_report.py
.venv/bin/flask --app wsgi llm-check
```
