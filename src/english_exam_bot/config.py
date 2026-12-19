"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated application settings."""

    telegram_bot_token: str
    gigachat_credentials: str
    gigachat_scope: str
    gigachat_model: str
    gigachat_verify_ssl_certs: bool
    dataset_dir: Path
    database_path: Path


def load_settings() -> Settings:
    """Load settings and fail early when required credentials are missing."""
    load_dotenv()
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    giga_credentials = os.getenv("GIGACHAT_CREDENTIALS", "").strip()
    giga_model = os.getenv("GIGACHAT_MODEL", "GigaChat-2").strip()
    missing = [
        name
        for name, value in (
            ("TELEGRAM_BOT_TOKEN", telegram_token),
            ("GIGACHAT_CREDENTIALS", giga_credentials),
            ("GIGACHAT_MODEL", giga_model),
        )
        if not value
    ]
    if missing:
        raise ValueError(
            "Не заданы обязательные переменные окружения: "
            + ", ".join(missing)
            + ". Скопируйте .env.example в .env и заполните значения."
        )
    return Settings(
        telegram_bot_token=telegram_token,
        gigachat_credentials=giga_credentials,
        gigachat_scope=os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS"),
        gigachat_model=giga_model,
        gigachat_verify_ssl_certs=os.getenv(
            "GIGACHAT_VERIFY_SSL_CERTS", "true"
        ).lower() in {"1", "true", "yes"},
        dataset_dir=Path(os.getenv("DATASET_DIR", "dataset")),
        database_path=Path(os.getenv("DATABASE_PATH", "data/progress.sqlite3")),
    )
