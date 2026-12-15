import re
from urllib.parse import urlsplit

from flask import abort, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db
from ..models import User, now
from . import bp, sso
from .providers import current_provider

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


UNSAFE_NEXT = re.compile(r"[\\\x00-\x20\x7f]")   # backslash, spaces and control characters


def safe_next(target):
    """Only follow ?next= links that stay on this site: a single-slash path. Browsers read "//host",
    "///host" and "/\\host" as another site, and ignore tabs and newlines inside a URL, so all of those
    are refused along with anything that has a scheme or host."""
    if target and target.startswith("/") and not target.startswith("//") and not UNSAFE_NEXT.search(target):
        parts = urlsplit(target)
        if not parts.scheme and not parts.netloc:
            return target
    return url_for("main.dashboard")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    provider = current_provider()
    if not provider.password_login:
        # University sign-in: the page only has the Microsoft button (or says it is not set up).
        return render_template("auth/login.html", provider=provider), (200 if provider.configured() else 503)
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email, auth_provider="local").first()
        if user and user.check_password(request.form.get("password", "")):
            user.last_login = now()
            db.session.commit()
            login_user(user, remember=bool(request.form.get("remember")))
            return redirect(safe_next(request.args.get("next")))
        flash("The email address or password is not correct.", "error")
    return render_template("auth/login.html", provider=provider)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    provider = current_provider()
    if not provider.registration:
        abort(404)
    form = {"name": "", "email": ""}
    if request.method == "POST":
        form = {"name": request.form.get("name", "").strip(),
                "email": request.form.get("email", "").strip().lower()}
        password = request.form.get("password", "")
        errors = []
        if not form["name"]:
            errors.append("Please enter your name.")
        if not EMAIL.match(form["email"]):
            errors.append("Please enter a valid email address.")
        elif User.query.filter_by(email=form["email"]).first():
            errors.append("There is already an account with this email address.")
        if len(password) < current_app.config["PASSWORD_MIN_LENGTH"]:
            errors.append(f"Your password must have at least {current_app.config['PASSWORD_MIN_LENGTH']} characters.")
        elif password != request.form.get("password2", ""):
            errors.append("The two passwords are not the same.")
        if not errors:
            user = User(email=form["email"], display_name=form["name"], auth_provider="local")
            user.set_password(password)
            user.last_login = now()
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Welcome! Your account has been created.", "success")
            return redirect(url_for("main.dashboard"))
        for e in errors:
            flash(e, "error")
    return render_template("auth/register.html", form=form,
                           min_length=current_app.config["PASSWORD_MIN_LENGTH"])


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have signed out.", "success")
    return redirect(url_for("auth.login"))


def _sso_provider():
    provider = current_provider()
    if not provider.sso or not provider.configured():
        abort(404)


@bp.route("/auth/sso/begin")
def sso_begin():
    """Start University sign-in: remember where to go afterwards, then go to Microsoft. A plain link, not
    a form, because the Content-Security-Policy's form-action 'self' would block a form redirecting there."""
    _sso_provider()
    session["sso_next"] = safe_next(request.args.get("next"))
    return sso.client().authorize_redirect(url_for("auth.sso_complete", _external=True))


# The redirect URI registered in Microsoft Entra ID (platform Web) for each app, one per registration:
#   https://lcapps.langcen.cam.ac.uk/<this app's path>/auth/sso/complete/azuread-tenant-oauth2/
# The trailing slash and the suffix are part of the registered string, and Microsoft compares it exactly.
SSO_COMPLETE_PATH = "/auth/sso/complete/azuread-tenant-oauth2/"


@bp.route(SSO_COMPLETE_PATH)
def sso_complete():
    """Microsoft sends the person back here. The state, nonce, token and signature are checked by Authlib,
    the tenant and the optional allowlist by app/auth/sso.py."""
    _sso_provider()
    try:
        token = sso.client().authorize_access_token()
        identity = sso.identity_from_claims(token.get("userinfo") or {}, current_app.config["AZURE_TENANT_ID"])
        sso.check_allowed(identity["email"])
    except sso.SSOError as exc:
        flash(str(exc), "error")
        return redirect(url_for("auth.login"))
    except sso.FAILURES as exc:
        current_app.logger.warning("Microsoft sign-in failed: %s: %s", type(exc).__name__, exc)
        flash("Signing in with your University account did not complete. Please try again.", "error")
        return redirect(url_for("auth.login"))
    user = sso.find_or_create_user(identity)
    login_user(user, remember=True)
    return redirect(safe_next(session.pop("sso_next", None)))
