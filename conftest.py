import pytest

from app import create_app
from database.db import get_db


@pytest.fixture
def app(tmp_path):
    application = create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test-splitora.sqlite3"),
        "SECRET_KEY": "test-key",
    })
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def seeded_people(app):
    with app.app_context():
        return {row["name"]: row["id"] for row in get_db().execute("SELECT id,name FROM users")}
