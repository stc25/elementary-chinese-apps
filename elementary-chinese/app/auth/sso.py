"""Sign in with a University of Cambridge account: Microsoft Entra ID, OpenID Connect (authorization code
flow), through Authlib. Not Raven and not SAML. The browser goes to login.microsoftonline.com for the
University tenant, the person signs in there (password and MFA are Microsoft's business, the app never
sees them), and Microsoft sends them back to /auth/sso/complete/azuread-tenant-oauth2/ with a signed ID token.

Who gets in: anyone who signs in to the Cambridge tenant. With SSO_REQUIRE_ALLOWLIST=true the email must
also match an AllowedLogin entry (see models.AllowedLogin and `flask allow`). The allowlist is off by default.
"""

import requests
from authlib.integrations.base_client import OAuthError
from authlib.integrations.flask_client import OAuth
from flask import current_app

try:
    from joserfc.errors import JoseError
except ImportError:  # older Authlib
    from authlib.jose.errors import JoseError

from .. import models
from ..extensions import db

CAMBRIDGE_TENANT = "49a50445-bdfa-4b79-ade3-547b4f3986e9"
EXTENSION = "entra_oauth"


class SSOError(Exception):
    """Sign-in refused. The message is safe to show the learner."""


# What can go wrong between our server and Microsoft: an error returned by Microsoft or a bad state
# (OAuthError), an ID token that fails validation, such as a wrong nonce, audience, issuer or signature,
# or an expired one (JoseError), and no connection to Microsoft (RequestException).
FAILURES = (OAuthError, JoseError, requests.RequestException)


def init_app(app):
    """Register the Entra client when SSO is the chosen provider and its credentials are set."""
    cfg = app.config
    if cfg["AUTH_PROVIDER"] != "entra" or not (cfg["AZURE_CLIENT_ID"] and cfg["AZURE_CLIENT_SECRET"]):
        return
    base = f"https://login.microsoftonline.com/{cfg['AZURE_TENANT_ID']}"
    oauth = OAuth()
    oauth.init_app(app)
    oauth.register(
        "entra",
        client_id=cfg["AZURE_CLIENT_ID"],
        client_secret=cfg["AZURE_CLIENT_SECRET"],
        authorize_url=f"{base}/oauth2/v2.0/authorize",
        access_token_url=f"{base}/oauth2/v2.0/token",
        jwks_uri=f"{base}/discovery/v2.0/keys",
        client_kwargs={"scope": "openid email profile"},
    )
    app.extensions[EXTENSION] = oauth


def client():
    return current_app.extensions[EXTENSION].entra


def identity_from_claims(claims, tenant):
    """The person's identity from the ID token's claims, or SSOError. The claims have been signed by
    Microsoft and checked by Authlib (signature, audience, expiry, nonce); the tenant and issuer are checked here."""
    if not tenant or claims.get("tid") != tenant or claims.get("iss") != f"https://login.microsoftonline.com/{tenant}/v2.0":
        raise SSOError("That Microsoft account is not in the University of Cambridge directory.")
    email = (claims.get("email") or claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
    if "@" not in email:
        raise SSOError("Microsoft did not return an email address for your account.")
    external_id = claims.get("oid") or claims.get("sub")
    if not external_id:
        raise SSOError("Microsoft did not identify your account.")
    name = (claims.get("name") or "").strip() or email.split("@")[0]
    return {"email": email, "external_id": external_id, "name": name[:100]}


def check_allowed(email):
    """Refuse unless the allowlist is off or the email matches an entry."""
    if current_app.config["SSO_REQUIRE_ALLOWLIST"] and not models.AllowedLogin.matches(email):
        raise SSOError("Your University account is not yet enabled for this course. "
                       "Please ask the Language Centre to add you.")


def find_or_create_user(identity):
    """The User for this Microsoft identity. An existing account with the same email (for example a
    local one made before SSO) is adopted rather than duplicated; Microsoft's email is trusted because
    the sign-in is restricted to the University tenant."""
    User = models.User
    user = User.query.filter_by(auth_provider="entra", external_id=identity["external_id"]).first()
    if user is None:
        user = User.query.filter_by(email=identity["email"]).first()
        if user is None:
            user = User(email=identity["email"], display_name=identity["name"])
            db.session.add(user)
        user.auth_provider = "entra"
        user.external_id = identity["external_id"]
    user.last_login = models.now()
    db.session.commit()
    return user
