from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str
    jwt_secret: SecretStr
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_from: str | None = None
    smtp_to: str | None = None
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    webhook_url: str | None = None
    console_origins: list[str] = ["http://127.0.0.1:8090", "http://localhost:8090"]
    demo_enabled: bool = False
    ollama_url: str | None = None
    ollama_model: str = "qwen2.5:3b"
    model_path: Path | None = None
    model_threshold: float | None = None
    redis_url: str = "redis://127.0.0.1:6379/0"
    approved_targets: dict[str, str] = {}

    @field_validator("jwt_secret")
    @classmethod
    def validate_signing_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode()) < 32:
            raise ValueError("JWT_SECRET needs at least 32 bytes")
        return value


@lru_cache
def settings() -> Settings:
    return Settings()
