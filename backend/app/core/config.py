from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Evidence Validation API"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    debug_mode: bool = True

    database_url: str = "sqlite:///./evidence_validation.db"
    upload_root: Path = Path("./data/uploads")
    export_root: Path = Path("./data/exports")
    index_root: Path = Path("./data/indices")

    frontend_origin: str = "http://localhost:3000"

    openai_api_key: str | None = None
    openai_model: str = "gpt-5.5"
    openai_embedding_model: str = "text-embedding-3-large"
    allow_mock_analysis: bool = True

    @field_validator("upload_root", "export_root", "index_root", mode="before")
    @classmethod
    def _coerce_path(cls, value: str | Path) -> Path:
        return Path(value)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_root.mkdir(parents=True, exist_ok=True)
    settings.export_root.mkdir(parents=True, exist_ok=True)
    settings.index_root.mkdir(parents=True, exist_ok=True)
    return settings
