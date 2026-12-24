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

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
