# Language Centre Chinese course apps

Three web courses in Mandarin Chinese for Cambridge staff and students, from the Language Centre, University
of Cambridge. Each is a separate Flask app with its own content, database, accounts and cookies, deployed as a
Docker container behind a Caddy reverse proxy.

| App | For | Folder | Address on lcapps |
|---|---|---|---|
| **Elementary Chinese** | independent learners, CEFR A2 → B1; all four skills, with a story set in Hangzhou | [`elementary-chinese/`](elementary-chinese/) | `/elementary-chinese` |
| **Reading Chinese** | researchers who need to read Chinese; A2 → B2, reading only, tap-to-gloss, traditional characters | [`reading-chinese/`](reading-chinese/) | `/reading-chinese` |
| **Chinese Culture and Society** | learners interested in Chinese history, culture and society; reading and listening | [`chinese-culture-and-society/`](chinese-culture-and-society/) | `/chinese-culture-and-society` |

All three are on `http://lcapps.langcen.cam.ac.uk/<address>` (redirected to HTTPS), and loosely follow the 2021 HSK
standard without being HSK preparation courses. Each has 15 units plus a formative assessment unit with no pass
mark. Marked exercises, spaced-repetition vocabulary review, and LLM feedback on writing and text conversation
(Ollama Cloud, `kimi-k3`) are shared features. Learners' writing and chats are never stored, only progress and scores.

## Where to look

| | |
|---|---|
| What each app is and how it is built | `README.md` and `CLAUDE.md` in each app folder |
| **Deploying to the lcapps server** (Docker, Caddy, University sign-in, backups) | [`deploy/README.md`](deploy/README.md) |
| How University SSO works in the sibling Academic Reading apps (the model for ours) | [`deploy/SSO_HANDOVER.md`](deploy/SSO_HANDOVER.md) |
| Course plan, syllabus, content format | `docs/` in each app |

## Try it locally

With Docker (the three apps and a local Caddy with the same path prefixes as the server):

```bash
cd deploy
docker compose -f docker-compose.dev.yml up -d --build
# http://localhost:8080/elementary-chinese/   /reading-chinese/   /chinese-culture-and-society/
```
Without Docker, from an app folder (Python 3.12):

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/flask --app wsgi run --debug --port 5050     # 5051 culture, 5052 reading
.venv/bin/python -m pytest
```
Register an account on first visit (development uses local email-and-password accounts). For LLM feedback, copy
the app's `.env.example` to `.env` and add an Ollama Cloud API key.

## Production in brief

- One Docker image per app (gunicorn, non-root, read-only filesystem); SQLite in a volume per app.
- Caddy strips the path prefix and the apps honour `X-Forwarded-Prefix`, so all three share one hostname.
- Sign-in is Microsoft Entra ID (University of Cambridge SSO) with an optional allowlist; see `deploy/README.md`, section 4.
- Secrets (`SECRET_KEY`, Entra client secrets, `OLLAMA_API_KEY`) live in `deploy/.env` on the server and are never committed.

## Licence and credits

© Language Centre, University of Cambridge. The course content, recordings and images are not openly licensed.
Tap-to-gloss uses [CC-CEDICT](https://cc-cedict.org/) (CC BY-SA 4.0), and vocabulary and grammar follow the HSK 2021
lists kept in each app's `HSK/` folder.
