"""Settings. Values come from environment variables (a .env file in development), with safe defaults
for development. Production must set SECRET_KEY, DATABASE_URL and the Ollama settings."""

import os
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-not-secret")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{ROOT / 'instance' / 'reading.db'}")
    CONTENT_DIR = Path(os.environ.get("CONTENT_DIR", ROOT / "content"))

    # Sign-in. "local" = accounts with a password stored here. A University single sign-on provider
    # can be added in app/auth/providers.py and selected here without changing the rest of the app.
    AUTH_PROVIDER = os.environ.get("AUTH_PROVIDER", "local")
    PASSWORD_MIN_LENGTH = 10

    # University sign-in (AUTH_PROVIDER=entra): Microsoft Entra ID, one app registration per app. The
    # tenant is the University of Cambridge's. With SSO_REQUIRE_ALLOWLIST=true only emails on the
    # allowlist (`flask allow add ...`) may sign in; by default any Cambridge account may.
    AZURE_CLIENT_ID = os.environ.get("AZURE_CLIENT_ID", "")
    AZURE_CLIENT_SECRET = os.environ.get("AZURE_CLIENT_SECRET", "")
    AZURE_TENANT_ID = os.environ.get("AZURE_TENANT_ID", "49a50445-bdfa-4b79-ade3-547b4f3986e9")
    SSO_REQUIRE_ALLOWLIST = os.environ.get("SSO_REQUIRE_ALLOWLIST", "").lower() in ("1", "true", "yes")
    REMEMBER_COOKIE_DURATION = timedelta(days=30)

    # LLM feedback through Ollama. The course uses Ollama Cloud (OLLAMA_URL=https://ollama.com,
    # OLLAMA_API_KEY set, OLLAMA_MODEL=kimi-k3); the defaults below are for a local Ollama server.
    OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:9b")
    OLLAMA_API_KEY = os.environ.get("OLLAMA_API_KEY", "")
    OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "120"))
    MY_TEXT_MAX = 2000   # characters a learner may paste into "My text"

    # Cookie names of their own, so that this app and the two companion courses can run side by side on one
    # host (cookies are shared across ports) without signing each other out.
    SESSION_COOKIE_NAME = "rc_session"
    REMEMBER_COOKIE_NAME = "rc_remember"
    # Behind the reverse proxy each app lives under a path prefix; COOKIE_PATH (e.g. /elementary-chinese)
    # keeps its cookies from being sent to the other apps. Empty = the whole site.
    COOKIE_PATH = os.environ.get("COOKIE_PATH", "")
    SESSION_COOKIE_PATH = COOKIE_PATH or None
    REMEMBER_COOKIE_PATH = COOKIE_PATH or "/"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True
    # The CSRF token in a page is valid for the whole sign-in session, not just an hour, so a page
    # left open while learning words can still be checked. It is still tied to the session cookie.
    WTF_CSRF_TIME_LIMIT = None


class ProductionConfig(Config):
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    CONTENT_DIR = ROOT / "tests" / "fixtures" / "content"   # sample units in the course format


CONFIGS = {"development": Config, "production": ProductionConfig, "test": TestConfig}
