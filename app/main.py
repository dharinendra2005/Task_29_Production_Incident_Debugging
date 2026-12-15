"""Flask application factory for OrderFlow API."""

from flask import Flask
from app.config import Config
from app.db import init_db
from app.routes import api_bp


def create_app(config_override: dict | None = None) -> Flask:
    """Create and configure the OrderFlow Flask application instance."""
    cfg = Config()
    app = Flask(__name__)
    app.config["APP_NAME"] = cfg.app_name
    app.config["APP_ENV"] = cfg.app_env
    app.config["DATABASE_PATH"] = cfg.database_path
    app.config["LOG_LEVEL"] = cfg.log_level
    app.config["LOG_FILE"] = cfg.log_file
    app.config["SECRET_KEY"] = cfg.api_secret_key

    if config_override:
        app.config.update(config_override)

    init_db(app.config["DATABASE_PATH"])
    app.register_blueprint(api_bp)
    return app
