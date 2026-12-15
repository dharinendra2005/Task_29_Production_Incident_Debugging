"""Shared pytest fixtures for OrderFlow API test suite."""

import pytest
from app import create_app


@pytest.fixture()
def app(tmp_path):
    """Create an isolated Flask app instance with temporary DB and log file."""
    db_file = tmp_path / "test_orderflow.db"
    log_file = tmp_path / "test_orderflow.log"
    flask_app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(db_file),
            "LOG_FILE": str(log_file),
            "LOG_LEVEL": "DEBUG",
        }
    )
    return flask_app


@pytest.fixture()
def client(app):
    """Return a Flask test client for making HTTP requests."""
    return app.test_client()
