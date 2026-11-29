from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    api_cors_origins: str = "http://localhost:3000"
    max_upload_size_bytes: int = 10 * 1024 * 1024
    storage_dir: Path = Path(__file__).resolve().parents[2] / "storage"
    database_path: Path = Path(__file__).resolve().parents[2] / "data" / "investigations.sqlite3"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
