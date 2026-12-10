from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, loaded from environment variables (12-factor)."""

    model_config = SettingsConfigDict(env_prefix="OPSPULSE_", env_file=".env", extra="ignore")

    app_name: str = "OpsPulse"
    environment: str = "development"
    database_url: str = "sqlite:///./opspulse.db"
    api_key: str = "change-me"  # required for write operations
    check_interval_seconds: int = 60
    check_timeout_seconds: float = 5.0
    enable_monitor: bool = True
    seed_demo_data: bool = True
    # Public demo: writes allowed without an API key, with caps and SSRF protection.
    demo_mode: bool = False
    demo_max_assets: int = 50
    demo_max_services: int = 12
    history_per_service: int = 500


settings = Settings()
