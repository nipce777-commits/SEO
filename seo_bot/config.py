from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """Central configuration for the StadioGo SEO/Growth Operator.

    Most fields are optional so the system can import and run in dry-run mode
    without any external credentials. Production access (Claude, Google,
    server) is enabled by filling in the relevant values.
    """

    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Datastores ---
    database_url: str = "postgresql://seo_user:seo_pass@localhost:5432/seo_db"
    redis_url: str = "redis://localhost:6379/0"
    qdrant_url: str = "http://localhost:6333"

    # --- LLM: Claude is the brain. OpenAI is optional, embeddings only. ---
    anthropic_api_key: SecretStr | None = None
    claude_model: str = "claude-opus-4-8"
    claude_effort: str = "high"  # low | medium | high | xhigh | max
    openai_api_key: SecretStr | None = None  # used only for Qdrant embeddings

    # --- SEO data sources ---
    serpapi_api_key: SecretStr | None = None
    dataforseo_api_key: SecretStr | None = None

    # --- Google Search Console / Google Ads ---
    gsc_credentials_json: str = ""  # path to service-account or OAuth credentials JSON
    gsc_site_url: str = ""  # e.g. "https://stadiogo.com/" (the GSC property)
    google_ads_config: str = ""  # path to google-ads.yaml (optional, later phase)

    # --- Outreach / publishing ---
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr | None = None
    wordpress_url: str = ""
    wordpress_user: str = ""
    wordpress_password: SecretStr | None = None

    # --- Target site ---
    base_site_url: str = "https://stadiogo.com"
    seed_keywords: str = (
        "football tickets,stadium tickets,champions league tickets,"
        "world cup tickets,match tickets,buy football tickets"
    )

    # --- Server Operator (how the operator reaches the physical server) ---
    operator_mode: str = "local"  # "local" (runs on the server) | "ssh"
    server_host: str = "192.168.77.50"
    server_user: str = ""
    server_ssh_key: str = ""  # path to private key, used only in "ssh" mode
    server_web_root: str = ""  # discovered/confirmed document root for the site
    backup_dir: str = "/var/backups/stadiogo-operator"

    # --- Safety / autonomy ---
    autonomy_level: str = "propose"  # propose | assisted | autonomous
    max_articles_per_day: int = 3
    max_outreach_per_day: int = 50
    require_backup_before_change: bool = True
    # Paths/areas the operator must NEVER modify (commerce-critical).
    do_not_touch: str = (
        "checkout,payment,nowpayments,cart,.env,wp-config.php,"
        "config/secrets,language,currency,search"
    )

    def seed_keyword_list(self) -> list[str]:
        return [k.strip() for k in self.seed_keywords.split(",") if k.strip()]

    def do_not_touch_list(self) -> list[str]:
        return [p.strip().lower() for p in self.do_not_touch.split(",") if p.strip()]


settings = Settings()
