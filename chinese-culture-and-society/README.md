# Chinese Culture and Society

A web-based course in Mandarin Chinese for independent learners interested in Chinese history, culture,
society, politics and literature. It starts at CEFR A2 and puts the weight on reading (towards B2) and
listening (B1+), with writing and speaking at A2+/B1. Loosely aligned with the 2021 HSK standard.

© Language Centre, University of Cambridge.

Companion to *Elementary Chinese* (`../General`), whose code it was copied from. The two apps run
independently, with their own databases and accounts.

## Status

App skeleton in place: the 11-part unit template (introduction, vocabulary with active and recognition
words, reading, extensive reading, listening, grammar, classical corner, writing, discussion, background,
self-check), the formative assessment and diagnostic profile, spaced-repetition review and LLM feedback.
No units written yet. Audio and hero images are placeholders. See [CLAUDE.md](CLAUDE.md) for the project
brief and [docs/course-plan.md](docs/course-plan.md) for the course plan.

## Running it locally

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/flask --app wsgi run --debug --port 5051
```
Then open http://localhost:5051 and create an account (accounts are separate from Elementary Chinese,
which runs on port 5050). For LLM feedback, put your Ollama Cloud API key in `.env` (see `.env.example`)
and check with `.venv/bin/flask --app wsgi llm-check`.

To see the unit pages before any unit is written, run the app on the test fixtures:

```bash
CONTENT_DIR=tests/fixtures/content .venv/bin/flask --app wsgi run --debug --port 5051
```

## Stack

- Flask application with a small database for learner accounts and progress tracking
- Vanilla HTML, CSS and JavaScript (no inline code; enforced by the Content-Security-Policy)
- LLM feedback on free-form writing and discussions through Ollama Cloud (`kimi-k3`)
- Course content as YAML files in the repository
- Recorded audio, added once the course is complete (a placeholder plays until then)
