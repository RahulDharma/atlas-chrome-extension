from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    gemini_timeout_seconds: float = Field(
        default=30.0,
        ge=1.0,
        le=120.0,
        alias="GEMINI_TIMEOUT_SECONDS",
    )

    host: str = Field(default="127.0.0.1", alias="HOST")
    port: int = Field(default=8000, ge=1, le=65535, alias="PORT")
    database_path: str = Field(default="./data/atlas.db", alias="DATABASE_PATH")

    def is_gemini_configured(self) -> bool:
        if not self.gemini_api_key:
            return False
        stripped = self.gemini_api_key.strip()
        return bool(stripped and stripped != "your_gemini_api_key_here")


@lru_cache
def get_settings() -> Settings:
    return Settings()
