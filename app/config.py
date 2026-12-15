"""Application configuration loader for OrderFlow API."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Config:
    """Runtime configuration populated from environment variables."""

    app_name: str = os.getenv("APP_NAME", "OrderFlow API")
    app_env: str = os.getenv("APP_ENV", "development")
    app_host: str = os.getenv("APP_HOST", "127.0.0.1")
    app_port: int = int(os.getenv("APP_PORT", "5000"))
    app_debug: bool = os.getenv("APP_DEBUG", "false").lower() == "true"
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()
    log_file: str = os.getenv("LOG_FILE", str(BASE_DIR / "logs" / "app.log"))
    database_path: str = os.getenv(
        "DATABASE_PATH", str(BASE_DIR / "data" / "orderflow.db")
    )
    api_secret_key: str = os.getenv("API_SECRET_KEY", "dev-only-placeholder")
