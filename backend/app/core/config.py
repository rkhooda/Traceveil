from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    api_cors_origins: str = "http://localhost:3000"
    max_upload_size_bytes: int = 10 * 1024 * 1024
    storage_dir: Path = Path(__file__).resolve().parents[2] / "storage"
    database_path: Path = Path(__file__).resolve().parents[2] / "data" / "investigations.sqlite3"
    ai_detection_model_id: str = "abacusai/Smaug-AI-Image-Detector"
    ai_detection_model_revision: str = "c7c95951e04a87b884a4ad479401b1128c3903bd"
    ai_detection_model_path: Optional[Path] = None
    ai_detection_cache_dir: Path = Path(__file__).resolve().parents[2] / "model_cache"
    ai_detection_device: str = "auto"
    ai_detection_inconclusive_margin: float = 0.05

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
