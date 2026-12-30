"""Environment-based configuration for the gateway.

All settings are prefixed with ``GATEWAY_`` and read from the environment or a
``.env`` file. Nothing is hardcoded per environment.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_ENVS = {"development", "staging", "production"}
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


class Settings(BaseSettings):
    """Gateway runtime configuration."""

    model_config = SettingsConfigDict(
        env_prefix="GATEWAY_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime
    env: str = "development"
    log_level: str = "INFO"
    host: str = "0.0.0.0"  # noqa: S104 - container binding; TLS terminates at the edge
    port: int = 8001
    workers: int = 1

    # Upstream vLLM (internal network only)
    vllm_base_url: str = "http://vllm:8000"
    vllm_timeout_seconds: float = 120.0
    vllm_stream_idle_timeout_seconds: float = 30.0
    vllm_connect_timeout_seconds: float = 5.0

    # Authentication
    api_key_store: Path = Path("/etc/gateway/keys.json")
    auth_required: bool = True

    # Limits
    max_body_bytes: int = 1_048_576
    max_prompt_chars: int = 30_000
    max_prompt_tokens: int = 8_000
    max_output_tokens: int = 4_096
    max_concurrent_requests: int = 32

    # Rate limiting (per API key)
    rate_limit_rpm: int = 60
    rate_limit_tpm: int = 100_000
    rate_limit_enabled: bool = True

    # CORS: comma-separated allowlist. Default is deny-all.
    cors_origins: str = ""

    # Observability
    metrics_enabled: bool = True

    # Model allowlist: comma-separated.
    allowed_models: str = "qwen2.5-7b-instruct"

    @field_validator("env")
    @classmethod
    def _validate_env(cls, value: str) -> str:
        if value not in VALID_ENVS:
            raise ValueError(f"GATEWAY_ENV must be one of {sorted(VALID_ENVS)}")
        return value

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        upper = value.upper()
        if upper not in VALID_LOG_LEVELS:
            raise ValueError(f"GATEWAY_LOG_LEVEL must be one of {sorted(VALID_LOG_LEVELS)}")
        return upper

    @field_validator("workers")
    @classmethod
    def _validate_workers(cls, value: int) -> int:
        if value < 1:
            raise ValueError("GATEWAY_WORKERS must be >= 1")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        """Parsed CORS allowlist (empty means deny all)."""

        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def allowed_model_list(self) -> list[str]:
        """Parsed model allowlist."""

        return [item.strip() for item in self.allowed_models.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.env == "production"


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the process-wide settings, loading them on first use."""

    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def set_settings(settings: Settings) -> None:
    """Replace the process-wide settings (used by tests)."""

    global _settings
    _settings = settings
