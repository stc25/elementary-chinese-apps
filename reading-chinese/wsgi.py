"""Entry point for a WSGI server in production (e.g. gunicorn wsgi:app) and for `flask run`."""

from app import create_app

app = create_app()
