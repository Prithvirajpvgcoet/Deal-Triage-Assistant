"""Backend configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./deal_triage.db"
    mcp_server_url: str = "http://localhost:8001/mcp"
    deals_path: str = str(Path(__file__).resolve().parent.parent.parent / "data" / "deals.json")

    reference_today: str = "2026-12-26"
    demo_mode: bool = True

    max_parallel_calls: int = 10
    mcp_timeout_seconds: float = 10.0
    mcp_max_retries: int = 2
    top_k_drafts: int = 10

    # Forecast & priority weights
    pg_weight: float = 1.5
    pmp_weight: float = 1.0

    # Rule thresholds
    low_bid_rate_threshold: float = 0.05
    pacing_behind_threshold: float = 90.0

    # LLM configuration (openai | ollama | fallback)
    llm_provider: str = "fallback"
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "qwen/qwen-2.5-7b-instruct"
    llm_api_key: str = ""
    llm_timeout_seconds: float = 30.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
