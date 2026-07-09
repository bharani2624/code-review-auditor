import os
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# env_file is a local-dev convenience only (a credentials/.env next to a git
# checkout of this repo) - it silently no-ops if missing, and real shell
# environment variables always take precedence regardless. This is what makes
# `pip install`-ing this package and exporting GEMINI_API_KEY etc. in your
# shell work from any directory, without needing this file to exist at all.
_REPO_ROOT_ENV_FILE = os.path.join(os.path.dirname(__file__), "../../credentials/.env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT_ENV_FILE,
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    # Provider selection: which LLM backend get_llm() builds. Both are
    # LangChain chat models supporting .with_structured_output() and tool
    # calling, so every call site in this codebase works unchanged either way.
    llm_provider: Literal["gemini", "groq"] = Field(default="gemini", alias="LLM_PROVIDER")

    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash", alias="GEMINI_MODEL")
    groq_api_key: str | None = Field(default=None, alias="GROQ_API_KEY")
    groq_model: str = Field(default="llama-3.3-70b-versatile", alias="GROQ_MODEL")
    github_token: str | None = Field(default=None, alias="GITHUB_TOKEN")
    static_analysis_timeout_seconds: int = Field(default=30, alias="STATIC_ANALYSIS_TIMEOUT_SECONDS")
    security_scan_timeout_seconds: int = Field(default=60, alias="SECURITY_SCAN_TIMEOUT_SECONDS")
    git_history_timeout_seconds: int = Field(default=15, alias="GIT_HISTORY_TIMEOUT_SECONDS")
    git_history_max_commits: int = Field(default=10, alias="GIT_HISTORY_MAX_COMMITS")
    log_dir: str = Field(default="./run_logs", alias="LOG_DIR")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")


settings = Settings()
