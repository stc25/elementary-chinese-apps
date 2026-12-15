"""Sign-in with a University account (Entra ID). The Microsoft round trip itself is replaced by the
claims it would return; the app's own handling of them is what is tested."""

import pytest
from flask import g
from app.auth import sso
from app.extensions import db
from app.models import AllowedLogin, User

TENANT = sso.CAMBRIDGE_TENANT
# The redirect URI registered in Entra: this path (with its trailing slash) under the app's public prefix.
SSO_COMPLETE = "/auth/sso/complete/azuread-tenant-oauth2/"


@pytest.fixture(autouse=True)
def _context(app):
    with app.app_context():
        yield


@pytest.fixture
def sso_app(app):
    app.config.update(AUTH_PROVIDER="entra", AZURE_CLIENT_ID="id", AZURE_CLIENT_SECRET="secret",
                      AZURE_TENANT_ID=TENANT, SSO_REQUIRE_ALLOWLIST=False)
    sso.init_app(app)
    return app


@pytest.fixture
def sso_client(sso_app):
    return sso_app.test_client()


def claims(**kw):
    base = {"iss": f"https://login.microsoftonline.com/{TENANT}/v2.0", "tid": TENANT, "oid": "oid-1", "email": "Abc123@cam.ac.uk", "name": "A. Learner"}
    base.update(kw)
    return base


def complete(monkeypatch, client, token_claims, query=""):
    class Fake:
        def authorize_access_token(self):
            return {"userinfo": token_claims}
    monkeypatch.setattr(sso, "client", lambda: Fake())
    return client.get(SSO_COMPLETE + query)


def test_login_page_offers_microsoft_and_no_password_form(sso_client):
    r = sso_client.get("/login")
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and "/auth/sso/begin" in html
    assert 'type="password"' not in html and sso_client.get("/register").status_code == 404


def test_login_page_says_when_sso_is_not_set_up(app):
    app.config.update(AUTH_PROVIDER="entra", AZURE_CLIENT_ID="", AZURE_CLIENT_SECRET="")
    r = app.test_client().get("/login")
    assert r.status_code == 503 and "/auth/sso/begin" not in r.get_data(as_text=True)


def test_begin_goes_to_the_cambridge_tenant(sso_client):
    r = sso_client.get("/auth/sso/begin")
    loc = r.headers["Location"]
    assert r.status_code == 302
    assert loc.startswith(f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/authorize?")
    assert "client_id=id" in loc and "state=" in loc and "nonce=" in loc and "redirect_uri=" in loc


def test_begin_sends_the_registered_redirect_uri(sso_client):
    """Microsoft compares the redirect URI to the registered one exactly: scheme, host, path, trailing slash."""
    from urllib.parse import parse_qs, urlsplit
    r = sso_client.get("/auth/sso/begin", base_url="https://lcapps.example.org")
    sent = parse_qs(urlsplit(r.headers["Location"]).query)["redirect_uri"][0]
    assert sent == "https://lcapps.example.org/auth/sso/complete/azuread-tenant-oauth2/"


def test_the_old_unsuffixed_return_address_is_gone(sso_client):
    assert sso_client.get("/auth/sso/complete").status_code == 404


def test_first_sign_in_creates_an_account_and_signs_in(sso_client, monkeypatch):
    r = complete(monkeypatch, sso_client, claims())
    assert r.status_code == 302 and r.headers["Location"].endswith("/dashboard")
    user = User.query.filter_by(email="abc123@cam.ac.uk").one()
    assert user.auth_provider == "entra" and user.external_id == "oid-1" and user.password_hash is None
    assert sso_client.get("/dashboard").status_code == 200


def test_second_sign_in_reuses_the_account(sso_client, monkeypatch):
    complete(monkeypatch, sso_client, claims())
    complete(monkeypatch, sso_client, claims())
    assert User.query.count() == 1


def test_existing_account_with_the_same_email_is_adopted(sso_client, monkeypatch):
    db.session.add(User(email="abc123@cam.ac.uk", display_name="Old", auth_provider="local"))
    db.session.commit()
    complete(monkeypatch, sso_client, claims())
    user = User.query.one()
    assert user.auth_provider == "entra" and user.external_id == "oid-1" and user.display_name == "Old"


def test_other_tenant_is_refused(sso_client, monkeypatch):
    r = complete(monkeypatch, sso_client, claims(tid="someone-else"))
    assert r.status_code == 302 and "/login" in r.headers["Location"] and User.query.count() == 0


def test_wrong_issuer_is_refused(sso_client, monkeypatch):
    complete(monkeypatch, sso_client, claims(iss="https://login.microsoftonline.com/evil/v2.0"))
    assert User.query.count() == 0


def test_missing_email_is_refused(sso_client, monkeypatch):
    complete(monkeypatch, sso_client, claims(email=None))
    assert User.query.count() == 0


def test_uses_preferred_username_when_there_is_no_email_claim(sso_client, monkeypatch):
    complete(monkeypatch, sso_client, claims(email=None, preferred_username="xyz9@cam.ac.uk"))
    assert User.query.one().email == "xyz9@cam.ac.uk"


def test_next_is_followed_only_on_this_site(sso_client, monkeypatch):
    with sso_client.session_transaction() as s:
        s["sso_next"] = "https://evil.example/"
    r = complete(monkeypatch, sso_client, claims())
    assert r.headers["Location"].endswith("/dashboard")


@pytest.mark.parametrize("error", [sso.JoseError("bad token"), sso.OAuthError("access_denied"),
                                   sso.requests.ConnectionError("down")])
def test_failures_between_us_and_microsoft_return_to_the_login_page(sso_client, monkeypatch, error):
    class Fake:
        def authorize_access_token(self):
            raise error
    monkeypatch.setattr(sso, "client", lambda: Fake())
    r = sso_client.get(SSO_COMPLETE)
    assert r.status_code == 302 and "/login" in r.headers["Location"] and User.query.count() == 0


def test_microsoft_error_returns_to_the_login_page(sso_client):
    r = sso_client.get(SSO_COMPLETE + "?error=access_denied&error_description=no")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


# --- allowlist (off by default) ---------------------------------------------------------------------

@pytest.mark.parametrize("entry,email,ok", [
    ("abc123@cam.ac.uk", "abc123@cam.ac.uk", True),
    ("abc123", "abc123@cam.ac.uk", True),
    ("abc123", "abc123@other.ac.uk", False),
    ("@ling.cam.ac.uk", "x@ling.cam.ac.uk", True),
    ("@ling.cam.ac.uk", "x@sub.ling.cam.ac.uk", False),
    ("@ling.cam.ac.uk", "x@cam.ac.uk", False),
])
def test_allowlist_matching(app, entry, email, ok):
    db.session.add(AllowedLogin(identifier=entry))
    db.session.commit()
    assert AllowedLogin.matches(email) is ok


def test_allowlist_is_not_enforced_by_default(sso_client, monkeypatch):
    complete(monkeypatch, sso_client, claims())
    assert User.query.count() == 1


def test_enforced_allowlist_refuses_unlisted_and_admits_listed(sso_app, sso_client, monkeypatch):
    sso_app.config["SSO_REQUIRE_ALLOWLIST"] = True
    complete(monkeypatch, sso_client, claims())
    assert User.query.count() == 0
    db.session.add(AllowedLogin(identifier="abc123"))
    db.session.commit()
    complete(monkeypatch, sso_client, claims())
    assert User.query.count() == 1


def test_removing_an_entry_ends_the_session_at_the_next_request(sso_app, sso_client, monkeypatch):
    sso_app.config["SSO_REQUIRE_ALLOWLIST"] = True
    entry = AllowedLogin(identifier="abc123")
    db.session.add(entry)
    db.session.commit()
    complete(monkeypatch, sso_client, claims())
    assert sso_client.get("/dashboard").status_code == 200
    db.session.delete(entry)
    db.session.commit()
    # The test's own app context is reused by requests, so drop Flask-Login's per-context user cache,
    # which in production is new for every request.
    g.pop("_login_user", None)
    assert sso_client.get("/dashboard").status_code == 302


def test_allow_commands(app):
    runner = app.test_cli_runner()
    assert "Added" in runner.invoke(args=["allow", "add", "ABC123", "--note", "Dr A"]).output
    assert "already" in runner.invoke(args=["allow", "add", "abc123"]).output
    assert runner.invoke(args=["allow", "add", "not valid!"]).exit_code != 0
    assert "abc123\tDr A" in runner.invoke(args=["allow", "list"]).output
    assert "Removed" in runner.invoke(args=["allow", "remove", "abc123"]).output
    assert runner.invoke(args=["allow", "remove", "abc123"]).exit_code != 0


def test_an_empty_tenant_setting_refuses_everyone():
    """No configured tenant must never mean "any tenant"."""
    with pytest.raises(sso.SSOError):
        sso.identity_from_claims({"tid": TENANT, "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
                                  "oid": "x", "email": "a@cam.ac.uk"}, "")
