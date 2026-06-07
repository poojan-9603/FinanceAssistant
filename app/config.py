"""Central configuration loaded from environment variables.

All secrets/keys are read from the environment (see .env.example). Nothing is
hard-coded so the app can be deployed to Render / Vercel / a container without
code changes.
"""
from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # --- LLM ---
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-1.5-flash", alias="GEMINI_MODEL")

    # --- Market data providers (3-tier fallback order is enforced in code) ---
    alpha_vantage_api_key: str = Field(default="", alias="ALPHA_VANTAGE_API_KEY")

    # --- News scraping ---
    news_user_agent: str = Field(
        default="Mozilla/5.0 (compatible; FinanceAssistant/1.0)",
        alias="NEWS_USER_AGENT",
    )

    # --- Behaviour ---
    request_timeout_s: float = Field(default=10.0, alias="REQUEST_TIMEOUT_S")
    max_news_items: int = Field(default=8, alias="MAX_NEWS_ITEMS")
    cache_ttl_s: int = Field(default=60, alias="CACHE_TTL_S")

    class Config:
        env_file = ".env"
        populate_by_name = True
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
