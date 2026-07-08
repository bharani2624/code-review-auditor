import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(os.path.dirname(__file__), "../credentials/.env"),
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash", alias="GEMINI_MODEL")
    github_token: str | None = Field(default=None, alias="GITHUB_TOKEN")
    static_analysis_timeout_seconds: int = Field(default=30, alias="STATIC_ANALYSIS_TIMEOUT_SECONDS")
    security_scan_timeout_seconds: int = Field(default=60, alias="SECURITY_SCAN_TIMEOUT_SECONDS")
    git_history_timeout_seconds: int = Field(default=15, alias="GIT_HISTORY_TIMEOUT_SECONDS")
    git_history_max_commits: int = Field(default=10, alias="GIT_HISTORY_MAX_COMMITS")
    log_dir: str = Field(default="./run_logs", alias="LOG_DIR")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

settings = Settings()
