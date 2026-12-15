"""Flask application factory for OrderFlow API."""

import time
import uuid
from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException
from app.config import Config
from app.db import init_db
from app.logger import configure_logging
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

    logger = configure_logging(app.config["LOG_LEVEL"], app.config["LOG_FILE"])
    init_db(app.config["DATABASE_PATH"])
    app.register_blueprint(api_bp)

    logger.info(
        "Application initialized: service=%s env=%s db=%s",
        app.config["APP_NAME"],
        app.config["APP_ENV"],
        app.config["DATABASE_PATH"],
    )

    @app.before_request
    def start_request_timer():
        g.request_id = request.headers.get("X-Request-ID") or f"req-{uuid.uuid4().hex[:8]}"
        g.start_time = time.perf_counter()
        logger.info("Incoming request: method=%s path=%s", request.method, request.path)

    @app.after_request
    def log_response(response):
        elapsed_ms = round((time.perf_counter() - getattr(g, "start_time", time.perf_counter())) * 1000, 2)
        level = logger.info
        if response.status_code >= 500:
            level = logger.error
        elif response.status_code >= 400:
            level = logger.warning
        level(
            "Request completed: method=%s path=%s status=%s duration_ms=%s",
            request.method,
            request.path,
            response.status_code,
            elapsed_ms,
        )
        response.headers["X-Request-ID"] = getattr(g, "request_id", "")
        return response

    @app.errorhandler(Exception)
    def handle_unhandled_exception(exc: Exception):
        if isinstance(exc, HTTPException):
            return jsonify({"error": exc.description, "request_id": getattr(g, "request_id", None)}), exc.code

        incident_id = f"inc-{uuid.uuid4().hex[:8]}"
        logger.critical(
            "Unhandled server exception: incident_id=%s method=%s path=%s error_type=%s error=%s",
            incident_id,
            request.method,
            request.path,
            type(exc).__name__,
            str(exc),
            exc_info=True,
        )
        return (
            jsonify(
                {
                    "error": "Internal Server Error",
                    "incident_id": incident_id,
                    "request_id": getattr(g, "request_id", None),
                }
            ),
            500,
        )

    return app
