from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = (
    f"sqlite:///{(BACKEND_DIR / 'storage' / 'elevateiq.db').as_posix()}"
)


class Settings(BaseSettings):
    app_name: str = "ElevateIQ API"
    database_url: str = DEFAULT_DATABASE_URL
    secret_key: SecretStr = SecretStr("")
    cf_account_id: str | None = None
    cf_api_token: SecretStr | None = None
    sam_enabled: bool = False
    environment: str = "development"
    vite_dev_origin: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def validate_secret_key(settings: Settings) -> None:
    secret_key = settings.secret_key.get_secret_value()
    if (
        len(secret_key) < 32
        or len(set(secret_key)) < 8
        or secret_key.casefold() in {"change-me", "secret", "password"}
    ):
        raise RuntimeError(
            "SECRET_KEY must be set to a unique, randomly generated value "
            "of at least 32 characters."
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
