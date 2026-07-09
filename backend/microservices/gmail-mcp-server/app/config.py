from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gmail_mcp_dry_run: bool = True
    gmail_access_token: Optional[str] = None
    gmail_client_id: Optional[str] = None
    gmail_client_secret: Optional[str] = None
    gmail_refresh_token: Optional[str] = None
    gmail_from_email: str = "support@example.com"
    gmail_api_base_url: str = "https://gmail.googleapis.com/gmail/v1"
    google_oauth_token_url: str = "https://oauth2.googleapis.com/token"


settings = Settings()
