import os
from pathlib import Path
from pydantic import BaseSettings, Field, PostgresDsn, SecretStr, AnyUrl

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    database_url: PostgresDsn = Field(..., env="DATABASE_URL")
    redis_url: str = Field("redis://localhost:6379/0", env="REDIS_URL")
    qdrant_url: AnyUrl = Field("http://localhost:6333", env="QDRANT_URL")
    openai_api_key: SecretStr | None = Field(None, env="OPENAI_API_KEY")
    serpapi_api_key: SecretStr | None = Field(None, env="SERPAPI_API_KEY")
    smtp_host: str = Field("", env="SMTP_HOST")
    smtp_port: int = Field(587, env="SMTP_PORT")
    smtp_user: str = Field("", env="SMTP_USER")
    smtp_password: SecretStr | None = Field(None, env="SMTP_PASSWORD")
    wordpress_url: str = Field("", env="WORDPRESS_URL")
    wordpress_user: str = Field("", env="WORDPRESS_USER")
    wordpress_password: SecretStr | None = Field(None, env="WORDPRESS_PASSWORD")
    dataforseo_api_key: SecretStr | None = Field(None, env="DATAFORSEO_API_KEY")
    base_site_url: str = Field("", env="BASE_SITE_URL")

    class Config:
        env_file = ENV_PATH
        env_file_encoding = "utf-8"


settings = Settings()
