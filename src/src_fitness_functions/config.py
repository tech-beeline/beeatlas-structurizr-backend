import os

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Пакет лежит в src/src_fitness_functions, поэтому корень репозитория — на три
# уровня выше (нужен для .env/.env_dev в корне).
_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)


class Settings(BaseSettings):
    gateway_url: str = ""
    api_key: str = ""
    api_secret: str = ""

    llm_api_url: str = ""
    llm_model: str = "Qwen3.8-27B"
    llm_api_key: str = ""
    llm_timeout_seconds: int = 300
    llm_max_tokens: int = 16384
    llm_temperature: float = 0.2
    llm_retry_count: int = 5
    llm_verify_ssl: bool = False
    llm_enable_thinking: bool = False
    adr02_max_adrs: int = 50
    adr02_concurrency: int = 5
    ff_manager_url: str = Field(
        default="",
        validation_alias=AliasChoices(
            "FF_MANAGER_URL", "INTEGRATION_FF_MANAGER_URL"
        ),
    )

    model_config = SettingsConfigDict(
        env_file=(
            os.path.join(_PROJECT_ROOT, ".env"),
            os.path.join(_PROJECT_ROOT, ".env_dev"),
        ),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
