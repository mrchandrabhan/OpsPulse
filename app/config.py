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


settings = Settings()
