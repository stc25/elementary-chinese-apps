# Course apps — server handover and dev stack

## Overview

Three Flask course apps from the Language Centre, University of Cambridge, one Docker container each
(gunicorn, `python:3.12-slim`), with a SQLite database per app in a Docker volume. Feedback on writing and
role-plays comes from Ollama Cloud (`OLLAMA_API_KEY`, model `kimi-k3`).

| App | Public path | Service / container | Loopback port | Dev port |
|---|---|---|---|---|
| Elementary Chinese | `/elementary-chinese/` | `elementary-chinese` | 8011 | 5050 |
| Chinese Culture and Society | `/chinese-culture-and-society/` | `chinese-culture-and-society` | 8013 | 5051 |
| Reading Chinese | `/reading-chinese/` | `reading-chinese` | 8012 | 5052 |

Each app is served by the Caddy reverse proxy at its own address on the lcapps host:

- Elementary Chinese: <http://lcapps.langcen.cam.ac.uk/elementary-chinese>
- Reading Chinese: <http://lcapps.langcen.cam.ac.uk/reading-chinese>
- Chinese Culture and Society: <http://lcapps.langcen.cam.ac.uk/chinese-culture-and-society>

Caddy redirects port 80 to HTTPS (see "TLS on lcapps"), so a learner who types the `http://` address lands on
the `https://` one, and the apps themselves run on HTTPS only: their session cookies are `Secure`, and
Microsoft only accepts `https` redirect URIs. A trailing slash is optional (`/elementary-chinese` is
redirected to `/elementary-chinese/`).

**Target:** the lcapps server (`lcapps.langcen.cam.ac.uk`), any Linux host with Docker and the Compose plugin
(written for Ubuntu 24.04), installed in a directory of your choice. Throughout, `<install-dir>` is that
directory (for example `/var/www/chinese-apps`). It sits next to the other stacks on the server (Academic
Reading, German Intermediate). The **independent Caddy project** lives in `/var/www/caddy-reverse-proxy`
and is the only thing that owns ports 80/443; this stack does not start a Caddy of its own.

This is the **deployment README**. For what each app does, see `elementary-chinese/README.md`,
`reading-chinese/README.md` and `chinese-culture-and-society/README.md` (and each `CLAUDE.md` for the project brief).

Files here:

```
docker-compose.yml        production stack (the three apps; joins the external `reverse-proxy` network)
Caddyfile.lcapps          the routes to add to the lcapps site block in the Caddy project
env.example               secrets template -> .env (keys, Ollama, Entra client ids and secrets)
SSO_HANDOVER.md           how sign-in works in the Academic Reading apps (the model for section 4)
docker-compose.dev.yml    local dev stack (Flask debug server + a local Caddy on :8080)
Caddyfile.dev             the local Caddy's config
```
Each app folder has a `Dockerfile`, `.dockerignore` and `requirements-prod.txt` (web dependencies plus gunicorn;
the audio tools and pytest stay in `requirements.txt` for development).

## 1. What to install on the server

Only Docker; no Python on the host. Same as the other lcapps stacks:

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 curl git ca-certificates
sudo usermod -aG docker $USER      # then log out and back in
docker compose version             # verify
```
(Or Docker's official repository: `docker-ce docker-ce-cli containerd.io docker-buildx-plugin
docker-compose-plugin`. Do not install both sets.) Rootless Docker or Podman also work for the apps
themselves; the caveats (ports below 1024, volumes under `~/.local/share/docker`, lingering) are the same as for
the Academic Reading stack. Never run `docker compose down -v` unless you mean to delete the databases.

Outbound HTTPS is needed to `ollama.com` and, for the first build, to Docker Hub and PyPI. Resources are
modest: about 1 GB RAM for the three apps and about 2 GB disk for images (the Elementary Chinese image
carries 83 MB of content and recordings).

## 2. Install

```bash
# Get the code into <install-dir> so that it contains deploy/ and the three app folders
cd <install-dir>/deploy
cp env.example .env                 # fill in the three SECRET_KEYs and OLLAMA_API_KEY
chmod 600 .env
#   python3 -c "import secrets; print(secrets.token_hex(32))"   makes a key; use a different one per app

docker network create reverse-proxy # once per server; the other lcapps stacks already created it
docker compose up -d --build
docker compose ps                   # all three "healthy"
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8011/login   # Elementary Chinese -> 200
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8012/login   # Reading Chinese    -> 200
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8013/login   # Culture and Society -> 200
```
Each app creates its (empty) database on first start. Nothing is public until Caddy routes to it (next
section). Override the loopback ports in `docker-compose.yml` if they clash with other stacks.

## 3. Reverse proxy

All three apps are mounted on a **sub-path** and expect the proxy to **strip the prefix** before forwarding.
Caddy's `handle_path` does that and sends the prefix as `X-Forwarded-Prefix`; the apps apply werkzeug
`ProxyFix`, so `url_for`, redirects, static files and the CSRF refresh URL all carry the prefix. There is no
per-app prefix setting, and the same image works at a site root. All three containers join the external
network `reverse-proxy`, so Caddy reaches them by service name (`elementary-chinese:8000`, and so on)
without any public ports.

Add the routes in `Caddyfile.lcapps` **inside the existing `lcapps.langcen.cam.ac.uk` site block** of
`/var/www/caddy-reverse-proxy/Caddyfile`, then validate and reload:

```bash
cd /var/www/caddy-reverse-proxy
docker compose exec caddy caddy validate --config /etc/caddy/Caddyfile
docker compose exec caddy caddy reload --config /etc/caddy/Caddyfile
```
Final addresses (as listed in the overview): `/elementary-chinese`, `/reading-chinese` and
`/chinese-culture-and-society` on `lcapps.langcen.cam.ac.uk`. Check each through Caddy once the routes are loaded
(a 302 to the trailing-slash address and then a 302 to `/login` or a 200 is right):

```bash
for a in elementary-chinese reading-chinese chinese-culture-and-society; do
  curl -skI --resolve lcapps.langcen.cam.ac.uk:443:127.0.0.1 https://lcapps.langcen.cam.ac.uk/$a | head -1
  curl -skIL --resolve lcapps.langcen.cam.ac.uk:443:127.0.0.1 https://lcapps.langcen.cam.ac.uk/$a/ | grep -E '^HTTP' | tail -1
done
curl -sI http://lcapps.langcen.cam.ac.uk/elementary-chinese | head -2     # from outside: redirects to https
```

### TLS on lcapps

`lcapps.langcen.cam.ac.uk` resolves to a University (UIS) front end that terminates the public TLS connection
and forwards to this server. The Caddy project therefore already uses a self-signed certificate
(`tls internal`, with `default_sni lcapps.langcen.cam.ac.uk` in its global options) instead of Let's Encrypt,
whose HTTP validation fails through the front end. Nothing in this stack changes that. The apps rely on
Caddy's `X-Forwarded-Proto: https` for their `Secure` session cookies, which works because Caddy itself
serves HTTPS. If UIS ever passes 443 straight through, only the Caddy project needs a real certificate.

A proxy other than Caddy (nginx) needs the same three things: strip the prefix
(`proxy_pass http://127.0.0.1:8011/;`), set `X-Forwarded-Prefix /elementary-chinese`, `X-Forwarded-Proto` and
`X-Forwarded-Host`, and use a read timeout of at least 180 s. LLM feedback calls can take that long, and
gunicorn's `--timeout` is 180.

## 4. Sign-in (University of Cambridge SSO)

Production uses `AUTH_PROVIDER=entra` (set in `docker-compose.yml`): **Microsoft Entra ID, OpenID Connect**
against the University tenant, through Authlib (`app/auth/sso.py`). It is not Raven or SAML. Learners click
"Sign in with your University account", authenticate at Microsoft (password and MFA are Microsoft's business,
the apps never see them) and return to `/auth/sso/complete`. Same pattern as the Academic Reading apps, written
up in `SSO_HANDOVER.md` (that one is Django and `social-auth`; the differences are listed below).
Password login and `/register` are off; the dev stack keeps `AUTH_PROVIDER=local`.

**Who may sign in.** Any account in the Cambridge tenant. The app checks the ID token's signature, audience,
expiry and nonce (Authlib) and that the issuer and `tid` are the University's. An optional **allowlist** is built
in but off: set `SSO_REQUIRE_ALLOWLIST=true` and only matching emails get in.

```bash
docker compose exec elementary-chinese flask --app wsgi allow add abc123 --note "Dr A"   # a CRSid = abc123@cam.ac.uk
docker compose exec elementary-chinese flask --app wsgi allow add someone@cam.ac.uk
docker compose exec elementary-chinese flask --app wsgi allow add @ling.cam.ac.uk        # that exact domain only
docker compose exec elementary-chinese flask --app wsgi allow list
docker compose exec elementary-chinese flask --app wsgi allow remove abc123
```
Each app has its own list. Removing an entry ends that person's session at their next request, unlike the
Django apps; a person who has no account yet gets one at first sign-in.

**Accounts.** Made at first sign-in (name and email from Microsoft, id = Entra `oid`). An existing account
with the same email, such as a local one, is adopted rather than duplicated. Sessions are kept for 30 days
("remember me" cookie). Learners' writing is still never stored.

### Entra app registrations (to do before go-live)

Each app needs its own **Web** registration in the University tenant, made by a University/UIS Entra admin
(`TODO: name/contact`). Request, for each app:

| App | Redirect URI (exact) |
|---|---|
| Elementary Chinese | `https://lcapps.langcen.cam.ac.uk/elementary-chinese/auth/sso/complete` |
| Reading Chinese | `https://lcapps.langcen.cam.ac.uk/reading-chinese/auth/sso/complete` |
| Chinese Culture and Society | `https://lcapps.langcen.cam.ac.uk/chinese-culture-and-society/auth/sso/complete` |

- Delegated permissions `openid`, `profile`, `email` only; no admin consent beyond that should be needed.
- Put each client id and secret in `deploy/.env` (`ELEMENTARY_AZURE_CLIENT_ID`, `..._AZURE_CLIENT_SECRET`, and so on),
  then `docker compose up -d`. Until they are set, `/login` shows "University sign-in is not set up yet" (HTTP 503).
- **The client secret expires** (Entra caps its lifetime). When it lapses, sign-in fails with an error from
  Microsoft on return. Record the expiry date, create a new secret, update `.env`, and `docker compose up -d`.
- The redirect URI must be `https` with the right host and prefix. The apps build it from `X-Forwarded-Proto`,
  `-Host` and `-Prefix` (section 3), which Caddy sends; `AADSTS50011` means one of these differs from the registration.

### What differs from `SSO_HANDOVER.md`
- Flask and Authlib, not Django and social-auth; the Cambridge tenant id is the same default (`AZURE_TENANT_ID` overrides it).
- The sign-in button is a **link** to `/auth/sso/begin`, not a POST form, because each app's Content-Security-Policy
  `form-action 'self'` would block a form that redirects to Microsoft. `state` and `nonce` protect the return.
- The allowlist is off by default, managed with `flask allow` (there is no admin site), and re-checked on every request.
- No email-and-password fallback and no groups; each app is one role.
- Like the handover: no test does a real Microsoft round trip. `tests/test_sso.py` covers the app's handling, and a
  one-off check drove Authlib's real code with a signed fake ID token (wrong nonce, audience, issuer, expiry and
  tenant are all refused), but **do a manual sign-in on lcapps after any change to the registration, proxy or settings.**

### Troubleshooting

| Symptom | Likely cause |
|---|---|
| "University sign-in is not set up yet", HTTP 503 | `*_AZURE_CLIENT_ID`/`_SECRET` empty, or the container wasn't recreated after editing `.env` |
| Microsoft `AADSTS50011` (reply URL mismatch) | redirect URI differs: http vs https, host, or missing prefix (see above) |
| Microsoft `AADSTS7000215` / `7000222` | client secret wrong or expired |
| Back on the login page with "Signing in ... did not complete" | see `docker compose logs <app>` for `Microsoft sign-in failed: <reason>` |
| "not yet enabled for this course" | allowlist is on and the email returned by Microsoft isn't on it (it may be an alias, not the CRSid address) |
| 400 "session has changed" on a POST after returning | a cookie problem: check `COOKIE_PATH` matches the prefix |

## 5. Configuration reference

Compose environment variables (`.env` next to `docker-compose.yml`):

| Variable | Notes |
|---|---|
| `ELEMENTARY_SECRET_KEY`, `READING_SECRET_KEY`, `CULTURE_SECRET_KEY` | Flask secret, one per app. Compose refuses to start if one is empty, and the app refuses to start in production with the development default. Changing one signs that app's learners out. |
| `ELEMENTARY_AZURE_CLIENT_ID`, `ELEMENTARY_AZURE_CLIENT_SECRET` (also `READING_...`, `CULTURE_...`) | Entra app registration per app (section 4). |
| `SSO_REQUIRE_ALLOWLIST` | `true` limits sign-in to the allowlist (section 4); default `false`. |
| `OLLAMA_API_KEY` | Ollama Cloud key, shared by the three apps. Without it, writing and chat feedback fail while all marked exercises keep working. |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Default `https://ollama.com` and `kimi-k3`. |

Set in `docker-compose.yml` (not secrets): `APP_ENV=production` (in the image), `COOKIE_PATH` (the app's
prefix, so cookies are not sent to the other apps), and `OLLAMA_TIMEOUT` (default 120 s; add it if needed).
Session cookies are `ec_session`/`ec_remember`, `rc_session`/`rc_remember` and `ccs_session`/`ccs_remember`.
`DATABASE_URL` is unset, so each app uses SQLite in its volume; set it to move to PostgreSQL (add `psycopg` to
that app's `requirements-prod.txt`).

Where state lives: account and progress databases and the dictionary cache are in the volumes
`deploy_elementary-instance`, `deploy_reading-instance` and `deploy_culture-instance` (mounted at
`/app/instance`; `deploy_` is the compose project name). **Student writing and chat transcripts are never
stored**, only accounts, progress and scores. Content, recordings and images are baked into the images.

**Gotcha:** editing content or code on disk has no effect on the running production containers until you
rebuild that service (see section 7).

## 6. Operations cheat-sheet

```bash
cd <install-dir>/deploy
docker compose ps
docker compose logs -f elementary-chinese           # or reading-chinese, chinese-culture-and-society
docker compose restart reading-chinese              # restart only
docker compose up -d --build chinese-culture-and-society   # redeploy one app
docker compose down                                  # stop (data volumes survive)
```
Check the LLM connection from inside a container:
`docker compose exec elementary-chinese flask --app wsgi llm-check`.

### Backup and restore

Back up the volumes (each holds one SQLite database):

```bash
mkdir -p backups
for v in elementary reading culture; do
  docker run --rm -v deploy_$v-instance:/i -v "$PWD/backups":/b alpine \
    tar czf /b/$v-$(date +%F).tgz -C /i .
done
```
Restore into a stopped app by extracting the archive into its volume the same way (`tar xzf ... -C /i`).
Keep backups out of git, as they hold learners' email addresses and password hashes.

## 7. Updating

```bash
cd <install-dir>
git pull                           # or copy the new code in
cd deploy && docker compose up -d --build
```
Accounts and progress survive in the volumes. Rebuild is needed for any change to code, content, recordings,
HSK lists or images, because they are baked into the image. Exercise ids must never change once learners use a
unit (progress is stored against them); see each app's `CLAUDE.md`. Note: SQLite tables are created on start,
but the apps have no migration tool, so a change to `models.py` that alters existing tables needs a manual
migration.

## 8. Dev stack (run it locally)

```bash
cd deploy
docker compose -f docker-compose.dev.yml up -d --build
```
- **Like lcapps, with the prefixes:** <http://localhost:8080/elementary-chinese/>,
  <http://localhost:8080/reading-chinese/>, <http://localhost:8080/chinese-culture-and-society/>
- **Each app at a site root:** <http://localhost:5050> (Elementary), <http://localhost:5051> (Culture and
  Society), <http://localhost:5052> (Reading). `.claude/launch.json` in the apps uses 5050–5053 for
  `flask run`, so stop the dev stack before using those.
- Code (`app/`) and `content/` are mounted read-only, and the Flask debug server reloads on edits to code,
  and content YAML is re-read when its file changes. Rebuild only if requirements change.
- `APP_ENV=development`, so cookies work over plain HTTP. Register an account on first visit (dev uses local
  accounts, kept in the dev volumes; University sign-in needs a registration and a public https URL). For LLM feedback, `export OLLAMA_API_KEY=...` before `up`.
- Stop: `docker compose -f docker-compose.dev.yml down` (add `-v` to delete the dev accounts).

Tests run outside the containers, as in each app's README (`.venv/bin/python -m pytest`).

## 9. Things to know

- Learners sign in with their University account (section 4), up to about 100 with 5–10 active at once. Local
  email-and-password accounts exist only in development (`AUTH_PROVIDER=local`).
- gunicorn runs 2 workers with 4 threads each and `--preload` (the app, and its tables, are created once before the
  workers fork). Threads matter because a feedback request waits on the LLM.
- The production containers run as a non-root user with a read-only root filesystem; only `/app/instance`
  and `/tmp` are writable.
- Because the apps share a hostname with the other lcapps stacks, cookie names differ and each is scoped to
  its own path. Moving to a new host signs learners out once, which is harmless.
- The Content-Security-Policy is set by the apps themselves, so Caddy needs no header rules.
