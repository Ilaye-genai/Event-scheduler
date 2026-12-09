"""Environment-backed configuration for EventMind."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

load_dotenv()


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(value, maximum))


@dataclass(frozen=True)
class Settings:
    model_provider: str = os.getenv("MODEL_PROVIDER", "anthropic").strip().lower()
    model: str = os.getenv("MODEL", "claude-sonnet-4-5").strip()
    max_revisions: int = _bounded_int("MAX_REVISIONS", 2, 0, 3)
    max_parallel_calls: int = _bounded_int("MAX_PARALLEL_CALLS", 3, 1, 6)
    app_timezone: str = os.getenv("APP_TIMEZONE", "Africa/Lagos").strip() or "UTC"


settings = Settings()


def local_today():
    """Return today's date in the configured application timezone."""
    try:
        tz = ZoneInfo(settings.app_timezone)
    except ZoneInfoNotFoundError:
        tz = timezone.utc
    return datetime.now(tz).date()


def required_api_key_name(provider: str | None = None) -> str:
    provider = (provider or settings.model_provider).lower()
    names = {
        "anthropic": "ANTHROPIC_API_KEY",
        "openai": "OPENAI_API_KEY",
    }
    if provider not in names:
        raise ValueError(
            f"Unsupported MODEL_PROVIDER '{provider}'. Use 'anthropic' or 'openai'."
        )
    return names[provider]


def validate_model_configuration() -> None:
    if not settings.model:
        raise ValueError("MODEL is empty. Set a model name in your .env file.")
    key_name = required_api_key_name()
    if not os.getenv(key_name):
        raise ValueError(
            f"{key_name} is missing. Add your provider API key to the environment or .env file."
        )
