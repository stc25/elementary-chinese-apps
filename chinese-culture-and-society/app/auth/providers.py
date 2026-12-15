"""Sign-in providers. The rest of the app only uses Flask-Login's current_user, so switching to
University single sign-on means adding a provider here and setting AUTH_PROVIDER; nothing else changes.

A single sign-on provider (Raven, now Microsoft Entra ID via OpenID Connect) would:
  - set password_login = False and registration = False,
  - send the browser to the identity provider in start_login(),
  - handle the provider's callback: find the User by (auth_provider, external_id), or create one from
    the name and email the provider returns, then call flask_login.login_user().
"""

from flask import current_app


class LocalProvider:
    """Accounts with an email address and a password stored (hashed) in our database."""
    name = "local"
    password_login = True
    registration = True
    sso = False

    @staticmethod
    def configured():
        return True


class EntraProvider:
    """University of Cambridge sign-in through Microsoft Entra ID (app/auth/sso.py). No passwords or
    registration here: a person's account is made the first time they sign in."""
    name = "entra"
    password_login = False
    registration = False
    sso = True

    @staticmethod
    def configured():
        cfg = current_app.config
        return bool(cfg["AZURE_CLIENT_ID"] and cfg["AZURE_CLIENT_SECRET"])


PROVIDERS = {"local": LocalProvider, "entra": EntraProvider}


def current_provider():
    return PROVIDERS[current_app.config["AUTH_PROVIDER"]]
