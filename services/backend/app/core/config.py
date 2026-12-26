from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _is_key_set(value: str | None, placeholder: str = "") -> bool:
    if not value:
        return False
    stripped = value.strip()
    return bool(stripped and stripped != placeholder)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_BACKEND_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Google Gemini
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    gemini_timeout_seconds: float = Field(
        default=30.0,
        ge=1.0,
        le=120.0,
        alias="GEMINI_TIMEOUT_SECONDS",
    )

    # NVIDIA API Catalog
    nvidia_api_key: str | None = Field(default=None, alias="NVIDIA_API_KEY")
    nvidia_model: str = Field(
        default="nvidia/nemotron-3.5-decision-8b",
        alias="NVIDIA_MODEL",
    )
    nvidia_chat_model: str = Field(
        default="",
        alias="NVIDIA_CHAT_MODEL",
    )
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        alias="NVIDIA_BASE_URL",
    )

    # OpenRouter Gateway
    openrouter_api_key: str | None = Field(default=None, alias="OPENROUTER_API_KEY")
    openrouter_model: str = Field(
        default="openai/gpt-4o-mini",
        alias="OPENROUTER_MODEL",
    )
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        alias="OPENROUTER_BASE_URL",
    )

    # Groq
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(
        default="llama-3.1-8b-instant",
        alias="GROQ_MODEL",
    )
    groq_base_url: str = Field(
        default="https://api.groq.com/openai/v1",
        alias="GROQ_BASE_URL",
    )

    # Shared provider timeout
    provider_timeout_seconds: float = Field(
        default=30.0,
        ge=1.0,
        le=120.0,
        alias="PROVIDER_TIMEOUT_SECONDS",
    )

    # Server & Database
    host: str = Field(default="127.0.0.1", alias="HOST")
    port: int = Field(default=8000, ge=1, le=65535, alias="PORT")
    database_path: str = Field(default="./data/atlas.db", alias="DATABASE_PATH")

    def is_gemini_configured(self) -> bool:
        return _is_key_set(self.gemini_api_key, "your_gemini_api_key_here")

    def is_nvidia_configured(self) -> bool:
        return _is_key_set(self.nvidia_api_key, "your_nvidia_api_key_here")

    def is_openrouter_configured(self) -> bool:
        return _is_key_set(self.openrouter_api_key, "your_openrouter_api_key_here")

    def is_groq_configured(self) -> bool:
        return _is_key_set(self.groq_api_key, "your_groq_api_key_here")


@lru_cache
def get_settings() -> Settings:
    return Settings()
