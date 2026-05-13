from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = Field(..., min_length=20)
    bot_mode: Literal["polling", "webhook"] = "polling"
    webhook_base_url: str = ""
    webhook_secret: str = ""

    channel_tg_id: int = 0
    channel_title: str = "Demo Channel"
    base_price_rub: int = 499
    owner_tg_id: int = 0

    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = "app"
    postgres_password: str = "change_me_locally"
    postgres_db: str = "manager_of_subs"

    redis_host: str = "redis"
    redis_port: int = 6379
    redis_password: str = ""

    postgres_ssl: bool = False

    app_env: Literal["dev", "staging", "prod"] = "dev"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    privacy_policy_url: str = "https://example.com/privacy"

    # If set, adds an "Open app" WebApp button to the main menu.
    # Example: https://mybot.duckdns.org/app
    miniapp_url: str = ""

    payments_enabled: bool = False

    yookassa_shop_id: str = ""
    yookassa_secret_key: str = ""
    yookassa_return_url: str = ""  # redirect URL shown to user after payment

    @property
    def database_url(self) -> str:
        url = (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )
        if self.postgres_ssl:
            url += "?ssl=require"
        return url

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"
        return f"redis://{self.redis_host}:{self.redis_port}/0"


@lru_cache
def get_settings() -> Settings:
    return Settings()
