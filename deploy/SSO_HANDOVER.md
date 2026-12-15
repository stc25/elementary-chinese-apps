# Cambridge SSO sign-in: handover

Written 2026-12-15 for whoever looks after these apps next. It covers how University of Cambridge sign-in works in
**Academic Reading v1** (`academic-reading/`) and **v2** (`academic-reading-eng/`), what to configure, and what tends to
go wrong. It describes the `auth` branch. For the full feature list and the groups and library side, see `docs/LOGIN.md`.

## 1. In one paragraph

Both apps are Django 5.2 projects. "Sign in with Cambridge University account" is **Microsoft Entra ID (Azure AD)
OAuth2** against the University tenant, run by `social-auth-app-django`. It is not Raven or Shibboleth/SAML. Signing in
with Microsoft is not enough on its own. The email Microsoft returns must also match an entry on the **allowlist**
(`AllowedLogin`, managed in the Django admin). If it doesn't, the person is refused before any account is created.
Sign-in is mandatory for the whole site. Each app has its own code copy, its own Entra app registration, its own
database, its own allowlist and its own admin users.

The two apps' `accounts/` packages and auth settings are almost identical. The differences are the cookie names
(`arm_*` in v1, `are_*` in v2), the public path, and the login-page copy. A change to auth in one almost certainly needs
making in the other.

## 2. The sign-in flow, step by step

1. An anonymous visitor requests any page. `AuthRequiredMiddleware` (`accounts/middleware.py`) redirects them to
   `accounts:login` with `?next=`. These paths are exempt: `/health`, `/static/`, `/django-admin/`, `/auth/`.
   If no sign-in method is configured at all, it serves a 503 "sign-in is not set up" page instead of a dead-end login page.
2. `accounts/login.html` shows the Microsoft button only when both `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET` are set
   (`accounts/context_processors.py`). **The button is a POST form** to `social:begin`. Current social-auth rejects GET
   with 405, so never link to `/auth/sso/login/azuread-tenant-oauth2/` directly.
3. social-auth redirects the browser to `https://login.microsoftonline.com/<tenant>/...`. The tenant defaults to the
   Cambridge tenant `49a50445-bdfa-4b79-ade3-547b4f3986e9` (`AZURE_TENANT_ID` overrides it). The user authenticates with
   University credentials and MFA. That happens entirely at Microsoft, and the app never sees the password.
4. Microsoft redirects back to `/auth/sso/complete/azuread-tenant-oauth2/` (URLs are mounted at `auth/sso/` in
   `academic_reading_django/urls.py`). social-auth exchanges the code for tokens using the client secret and reads the
   user's details.
5. The **pipeline** (`SOCIAL_AUTH_PIPELINE` in `settings.py`) runs in this order:

   | Step | What it does |
   |---|---|
   | `social_details`, `social_uid`, `auth_allowed` | stock social-core |
   | `accounts.pipeline.enforce_allowlist` | **the gate.** `AllowedLogin.matches(email)`. No match raises `NotAllowlisted`. The error is shown on the login page: "Your Cambridge account isn't on the allowed list…". No user row is created. Matching entry ids are passed down the pipeline. |
   | `social_user` | finds an existing Microsoft association |
   | `associate_by_email` | **reuses an admin-created account that has the same email** instead of creating a duplicate |
   | `get_username`, `create_user`, `associate_user`, `load_extra_data`, `user_details` | stock. Username is the full email (`SOCIAL_AUTH_USERNAME_IS_FULL_EMAIL`). |
   | `accounts.pipeline.finish_login` | refuses inactive users, fills in a blank email, links a person-specific allowlist entry to the user (`matched_user`), and reports the login to the optional monitor |
   | `accounts.pipeline.sync_groups` | adds the user to every group attached to any matching allowlist entry. **Additive only; it never removes.** |

6. Django logs the user in (session cookie) and redirects to `next`, or to the library (`reading:home`).
   Logout is `POST /auth/logout/`.

Errors in the pipeline don't raise a 500. `SOCIAL_AUTH_RAISE_EXCEPTIONS = False`, and the exception message goes to
`SOCIAL_AUTH_LOGIN_ERROR_URL` (the login page) via `SocialAuthExceptionMiddleware`. (`RAISE_EXCEPTIONS = DEBUG` is also
set in `settings.py`, but social-auth doesn't read that name; the setting that counts is `SOCIAL_AUTH_RAISE_EXCEPTIONS`.)

## 3. The allowlist

Model `accounts.AllowedLogin` (admin: **Accounts → Allowed logins**). `identifier` is stored lower-cased and may be:

- an exact email: `abc123@cam.ac.uk`
- a bare CRSid: `abc123`. This only matches `abc123@cam.ac.uk`.
- a whole domain: `@ling.cam.ac.uk`. This matches that exact domain only, not sub-domains.

Each entry can also carry **groups**. Groups decide which library texts the person can see (see `docs/LOGIN.md`, "Groups
and texts"). Saving an entry immediately adds any *existing* matching accounts to its groups. People without an account get
their groups at first sign-in, and every later sign-in re-applies them.

**Adding someone is the usual support task.** Add their CRSid or email as an entry, plus any groups.

## 4. Configuration

Per app, in `academic_reading_django/.env` (template: `.env.production.example`). The file is not in git.

| Variable | Notes |
|---|---|
| `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET` | from the Entra app registration. Empty means the button is hidden. |
| `AZURE_TENANT_ID` | leave unset for Cambridge |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | must include `lcapps.langcen.cam.ac.uk` / `https://lcapps.langcen.cam.ac.uk` |
| `PUBLIC_PATH`, `FORCE_SCRIPT_NAME`, `STATIC_URL` | `/academic-reading/` (v1) or `/academic-reading-eng/` (v2). These make the generated redirect URI include the path prefix. |
| `EMAIL_PASSWORD_LOGIN_ENABLED` and `EMAIL_*` | the non-Cambridge fallback (admin-created email and password accounts). Cambridge addresses are refused by that form and must use SSO. |
| `MONITOR_URL`, `MONITOR_TOKEN`, `MONITOR_APP_NAME` | optional login reporting to the CNLP monitor, fire-and-forget. Inactive unless all three are set. |

### Entra app registrations

Each app needs its own **Web** registration in the University tenant. The redirect URIs must match exactly:

- v1: `https://lcapps.langcen.cam.ac.uk/academic-reading/auth/sso/complete/azuread-tenant-oauth2/`
- v2: `https://lcapps.langcen.cam.ac.uk/academic-reading-eng/auth/sso/complete/azuread-tenant-oauth2/`

The client secret **expires** (Entra caps the lifetime). Record the expiry date wherever the team tracks such things.
When it lapses, SSO breaks with an error from Microsoft on return, not at the button. Rotate it by creating a new secret in
Entra, putting it in `.env`, then `docker compose up -d` for that service. The registration owner is a University/UIS
Entra admin, not something in this repo. **Find out who owns the registrations and note them here:** `TODO: name/contact`.

## 5. Where it runs

- `/var/www/academic-reading/docker-compose.yml` runs both apps (`academic-reading` on 8001, `academic-reading-eng` on
  8002, bound to localhost) with a MariaDB each. Both join the external `reverse-proxy` Docker network.
- Caddy now lives in a **separate project**, `/var/www/caddy-reverse-proxy/` (it was moved out of this repo; the removal is
  still uncommitted in git status). It listens for `lcapps.langcen.cam.ac.uk`, strips `/academic-reading[-eng]` and proxies
  to the containers. The UIS front end terminates public TLS.
- **The redirect URI must be https.** Django builds it from the request, so it relies on
  `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` and on the proxy sending `X-Forwarded-Proto`. If Microsoft
  says the redirect URI doesn't match, check the scheme, host and path prefix first.
- Session and CSRF cookies are `Secure` unless `DJANGO_DEBUG=true`, scoped to the app's path, and named per app so v1, v2 and
  the sibling apps on the same host don't overwrite each other. The session lasts a year.

## 6. Things that will surprise you

- **Removing an allowlist entry doesn't sign anyone out.** `enforce_allowlist` runs only at sign-in, and the auth gate only
  checks `is_authenticated`. An existing session cookie lives up to a year. To cut someone off now, also set the user
  **inactive** (or delete their sessions) in the admin. Inactive users are refused at sign-in in `finish_login`, but an
  already-logged-in inactive user is dropped on the next request by Django's `ModelBackend`.
- **Group changes are additive.** Taking someone off an entry or group never removes the groups they already have. Remove
  them from the user in the admin.
- **`associate_by_email`** means an admin-created account and an SSO account with the same email become one account. That
  is intended. It also means the email Microsoft returns is trusted as identity, which is acceptable here because the
  tenant is the University's own.
- **Anonymous history from before sign-in became mandatory** is unreachable. The rows are still in the database.
- **Login throttle** (email form only) is per gunicorn worker. It doesn't apply to SSO.
- **MariaDB** warns `models.W036` about a conditional unique constraint. This is known and harmless.
- **Tests**: `DATABASE_URL= PUBLIC_PATH= FORCE_SCRIPT_NAME= STATIC_URL=/static/ python manage.py test accounts reading` from
  each app's `academic_reading_django/`. `accounts/tests/test_sso_wiring.py` checks the begin URL points at the Cambridge
  tenant, and that the allowlist runs before `create_user`. **No automated test does a real Microsoft round trip**, so
  after any change to settings, the proxy or the registration, do a manual sign-in as a final check.
  `test_redirect_uri_is_https_behind_the_proxy` fails when run inside the container image with social-auth-core 6.x. This is a
  known issue unrelated to the apps' behaviour.

## 7. Troubleshooting

| Symptom | Likely cause |
|---|---|
| No Microsoft button, only "Cambridge sign-in is not yet available" | `AZURE_CLIENT_ID` / `AZURE_CLIENT_SECRET` empty in that app's `.env`, or the container wasn't recreated after editing |
| 503 "sign-in is not set up" | neither SSO nor email login is configured |
| Microsoft error `AADSTS50011` (reply URL mismatch) | the Entra redirect URI differs from the one the app sent: http vs https, wrong host, or missing path prefix. See section 5. |
| Microsoft error `AADSTS7000215/7000222` (bad or expired secret) | the client secret expired or was mistyped |
| Signs in at Microsoft, bounced back with "isn't on the allowed list" | no matching `AllowedLogin`. Check the exact address Microsoft returns (it could be an alias, not the CRSid address). |
| 405 on `/auth/sso/login/...` | sign-in must start with POST (use the button) |
| 403 CSRF on the login POST | `DJANGO_CSRF_TRUSTED_ORIGINS` missing the https origin, or the cookie path/name is wrong behind the proxy |
| Works for one app, not the other | each has its own registration, secret, `.env` and allowlist |

Useful commands, from `/var/www/academic-reading`:

```bash
docker compose logs -f academic-reading            # or academic-reading-eng
docker compose exec academic-reading python manage.py createsuperuser
docker compose exec academic-reading python manage.py shell   # e.g. AllowedLogin.matches("abc123@cam.ac.uk")
```

## 8. Where the code is

| Concern | File (same path in both apps, under `academic_reading_django/`) |
|---|---|
| Backend, pipeline order, tenant, cookies, proxy settings | `academic_reading_django/settings.py` |
| URL mounting | `academic_reading_django/urls.py` |
| Allowlist gate, group sync, login report | `accounts/pipeline.py` |
| Allowlist model and matching rules | `accounts/models.py` |
| Auth gate | `accounts/middleware.py` |
| Button visibility flags | `accounts/context_processors.py` |
| Login and logout views | `accounts/views.py` |
| Login page | `accounts/templates/accounts/login.html` |
| Admin for users, groups, allowlist | `accounts/admin.py` |
| Tests | `accounts/tests/test_pipeline.py`, `test_sso_wiring.py`, `test_allowedlogin.py`, `test_middleware.py` |

Dependencies of note: `social-auth-app-django>=6.0.0` (pulls in a social-auth-core with the PyJWT fixes), `Django>=5.2,<5.3`,
`django-unfold` (admin theme).

An older reference implementation of the same pattern is `/var/www/french-chat/frenchbot_django` (noted in
`docs/AUTH_AND_GROUPS.md`). The other apps on lcapps (german-intermediate, chinese-literary-reading) are separate projects
and are not covered here.
