from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    beyond_xi_env: Literal["development", "test", "production"] = "development"
    mongodb_uri: SecretStr
    mongodb_database: str
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"
    mongodb_server_selection_timeout_ms: int = 5000
    ml_artifact_root: Path = PROJECT_ROOT
    model_registry_path: Path = (
        PROJECT_ROOT
        / "data"
        / "processed"
        / "model_experiments"
        / "explainability"
        / "model_registry.json"
    )
    jwt_secret_key: SecretStr = SecretStr("dev-insecure-secret-change-in-production")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]
