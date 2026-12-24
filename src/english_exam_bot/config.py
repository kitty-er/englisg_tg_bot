"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated application settings."""

    telegram_bot_token: str
    groq_api_key: str
    groq_base_url: str
    groq_model: str
    dataset_dir: Path
    database_path: Path


def load_settings() -> Settings:
    """Load settings and fail early when required credentials are missing."""
    load_dotenv()
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    groq_api_key = os.getenv("GROQ_API_KEY", "").strip()
    groq_base_url = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip()
    groq_model = os.getenv("GROQ_MODEL", "").strip()
    missing = [
        name
        for name, value in (
            ("TELEGRAM_BOT_TOKEN", telegram_token),
            ("GROQ_API_KEY", groq_api_key),
            ("GROQ_MODEL", groq_model),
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
        groq_api_key=groq_api_key,
        groq_base_url=groq_base_url,
        groq_model=groq_model,
        dataset_dir=Path(os.getenv("DATASET_DIR", "dataset")),
        database_path=Path(os.getenv("DATABASE_PATH", "data/progress.sqlite3")),
    )
