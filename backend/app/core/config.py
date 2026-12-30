from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent

# JWT_ALGORITHM is intentionally fixed to HS256. HS256 is the only supported
# signing/verification algorithm; no other algorithm is accepted at encode or
# decode time. This prevents algorithm-confusion attacks (e.g. "none" or
# asymmetric algorithms) via configuration.
_SUPPORTED_JWT_ALGORITHMS = ("HS256",)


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
    cricsheet_data_root: Path = PROJECT_ROOT / "data" / "processed" / "cricsheet"
    jwt_secret_key: SecretStr = SecretStr("dev-insecure-secret-change-in-production")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # Default JWT secret is intentionally insecure and must never be used in
    # production. It is rejected outright when running in production.
    _INSECURE_JWT_SECRET = "dev-insecure-secret-change-in-production"
    _MIN_JWT_SECRET_LENGTH = 32

    @field_validator("jwt_algorithm")
    @classmethod
    def _jwt_algorithm_must_be_hs256(cls, value: str) -> str:
        if value not in _SUPPORTED_JWT_ALGORITHMS:
            raise ValueError(
                f"JWT_ALGORITHM must be one of {_SUPPORTED_JWT_ALGORITHMS}; "
                f"got {value!r}. Only HS256 is supported."
            )
        return value

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        if self.beyond_xi_env == "production":
            secret = self.jwt_secret_key.get_secret_value()
            if secret == self._INSECURE_JWT_SECRET:
                raise ValueError(
                    "JWT_SECRET_KEY must not be the default insecure value in production"
                )
            if len(secret) < self._MIN_JWT_SECRET_LENGTH:
                raise ValueError(
                    "JWT_SECRET_KEY must be at least 32 characters in production"
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]
