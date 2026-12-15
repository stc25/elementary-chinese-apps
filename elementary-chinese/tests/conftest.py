import pytest

from app import create_app
from app.extensions import db


@pytest.fixture
def app():
    app = create_app("test")
    yield app
    with app.app_context():
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, email="alex@example.org", password="correct horse battery", name="Alex"):
    return client.post("/register", data={"name": name, "email": email,
                                          "password": password, "password2": password},
                       follow_redirects=True)


@pytest.fixture
def signed_in(client):
    register(client)
    return client
