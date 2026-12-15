"""Reading Chinese — Flask application. © Language Centre, University of Cambridge."""

import os
from datetime import date

from pathlib import Path

import click
from flask import Flask, jsonify, render_template, request, url_for
from flask_wtf.csrf import CSRFError, generate_csrf
from werkzeug.middleware.proxy_fix import ProxyFix

from . import charts
from .config import CONFIGS
from .extensions import csrf, db, login_manager

COURSE_TITLE = "Reading Chinese"
# Alt text for the landing image (images_prompts/landing.md); update it to match the final image.
LANDING_ALT = ("A desk by a library window with an open book, a notebook, a phone showing a dictionary app "
               "and a cup of tea, with bookshelves behind and a lawn and willows outside.")


def create_app(config_name=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(CONFIGS[config_name or os.environ.get("APP_ENV", "development")])
    os.makedirs(app.instance_path, exist_ok=True)

    if app.config.get("SECRET_KEY") == "dev-only-not-secret" and not app.debug and \
            (config_name or os.environ.get("APP_ENV")) == "production":
        raise RuntimeError("SECRET_KEY must be set in production.")

    # Behind Caddy: it strips this app's path prefix and sends it as X-Forwarded-Prefix, along with the
    # original scheme and host, so url_for, redirects and Secure cookies see the public URL.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to continue."

    from .models import AllowedLogin, User

    @login_manager.user_loader
    def load_user(user_id):
        user = db.session.get(User, int(user_id))
        # With the allowlist on, taking someone off it ends their session at their next request.
        if (user and user.auth_provider == "entra" and app.config["SSO_REQUIRE_ALLOWLIST"]
                and not AllowedLogin.matches(user.email)):
            return None
        return user

    from . import auth, main
    app.register_blueprint(auth.bp)
    app.register_blueprint(main.bp)

    from .auth import cli as auth_cli, sso
    sso.init_app(app)
    app.cli.add_command(auth_cli.allow)

    from .content import bilingual, mixed, rich, ruby, script
    app.jinja_env.filters["zh"] = lambda text, overrides=None, trad=False: ruby(text, overrides, trad=trad)
    app.jinja_env.filters["zhw"] = lambda text, overrides=None, trad=False: ruby(text, overrides, words=True,
                                                                               trad=trad)
    app.jinja_env.filters["mixed"] = mixed
    app.jinja_env.filters["script"] = script
    app.jinja_env.filters["rich"] = rich
    app.jinja_env.filters["bilingual"] = bilingual
    app.jinja_env.globals["copyright_year"] = date.today().year
    app.jinja_env.globals.update(chart_svg=charts.svg, chart_table=charts.table)
    app.jinja_env.globals["course_title"] = COURSE_TITLE

    def hero_exists(name):
        return bool(name) and (Path(app.static_folder) / "img" / "hero" / name).is_file()

    def hero_src(name):
        """URL of a hero image in static/img/hero/, or of the placeholder until the image exists."""
        return url_for("static", filename=f"img/hero/{name if hero_exists(name) else 'placeholder.svg'}")

    def hero_alt(name, alt):
        """The image's alt text; empty for the placeholder, which shows nothing a reader needs."""
        return alt if hero_exists(name) else ""
    app.jinja_env.globals.update(hero_src=hero_src, hero_alt=hero_alt, landing_alt=LANDING_ALT)

    @app.errorhandler(404)
    def not_found(_):
        return render_template("errors/404.html"), 404

    @app.errorhandler(CSRFError)
    def csrf_error(exc):
        """A page's token no longer matches the session (e.g. the browser was closed and the learner
        was signed in again by the remember-me cookie). Scripts get JSON and fetch a new token."""
        if request.is_json:
            return jsonify(error="Your session has changed. Please reload the page.", csrf=True), 400
        return exc.description, 400

    @app.route("/csrf-token")
    def csrf_token_refresh():
        """A fresh CSRF token for the current session (static/js/main.js postJSON uses it)."""
        response = jsonify(token=generate_csrf())
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.after_request
    def security_headers(response):
        # All scripts and styles live in separate files, so the browser can refuse inline code.
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
            "frame-ancestors 'none'; form-action 'self'")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    with app.app_context():
        db.create_all()

    register_commands(app)
    return app


def register_commands(app):
    @app.cli.command("llm-check")
    def llm_check():
        """Send a short test request to the configured Ollama model."""
        from .llm import LLMError, OllamaClient
        client = OllamaClient.from_app()
        click.echo(f"Asking {client.model} at {client.url} …")
        schema = {"type": "object", "properties": {"reply": {"type": "string"}}, "required": ["reply"]}
        try:
            answer = client.chat_json(
                [{"role": "user", "content": "Say hello in one short English sentence. Reply as JSON with the key 'reply'."}],
                schema)
        except LLMError as exc:
            raise click.ClickException(str(exc))
        click.echo(f"OK: {answer['reply']}")
