from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    openai_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DASHSCOPE_API_KEY", "OPENAI_API_KEY"),
    )
    openai_base_url: str = Field(
        default="https://dashscope.aliyuncs.com/compatible-mode/v1",
        validation_alias=AliasChoices("QWEN_BASE_URL", "OPENAI_BASE_URL"),
    )
    model_name: str = Field(
        default="qwen-max",
        validation_alias=AliasChoices("QWEN_MODEL_NAME", "MODEL_NAME"),
    )
    codefix_home: Path = Field(default=Path(".codefix"), alias="CODEFIX_HOME")
    shell_timeout: int = Field(default=60, alias="CODEFIX_SHELL_TIMEOUT")

    @property
    def use_mock_llm(self) -> bool:
        return not bool(self.openai_api_key)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.codefix_home.mkdir(parents=True, exist_ok=True)
    return settings
