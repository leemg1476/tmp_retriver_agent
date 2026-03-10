"""Runtime settings for the hidden context discovery app."""

import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel

from src.utils.env_loader import ROOT_DIR


def _localize_service_url(raw_url: str | None, default_url: str) -> str:
    """Map docker-compose service URLs to localhost when running outside Docker."""
    if not raw_url:
        return default_url

    if os.getenv("DOCKER_ENV") == "1":
        return raw_url

    parsed = urlparse(raw_url)
    if parsed.hostname and parsed.hostname.startswith("mcp_"):
        fallback = urlparse(default_url)
        return parsed._replace(netloc=f"{fallback.hostname}:{parsed.port or fallback.port}").geturl()
    return raw_url


class Settings(BaseModel):
    """Application settings."""

    app_name: str = "Hidden Context Discovery Agent"
    market_data_url: str
    tavily_url: str
    market_data_mcp_url: str
    tavily_mcp_url: str
    request_timeout_seconds: float = 45.0
    default_stock_period: str = "3mo"
    default_indicator_period: str = "6mo"
    default_news_days: int = 14
    max_signal_news_items: int = 5
    use_llm_analyzer: bool = True
    openai_api_key: str | None = None
    openai_model: str = "gpt-5-mini"
    openai_request_timeout_seconds: float = 90.0
    openai_max_output_tokens: int = 5000
    openai_reasoning_effort: str = "low"
    save_analysis_reports: bool = True
    analysis_report_dir: Path = ROOT_DIR / "artifacts" / "analysis_reports"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached app settings."""
    market_data_url = _localize_service_url(
        os.getenv("MCP_MARKET_DATA_URL"),
        "http://127.0.0.1:8001",
    )
    tavily_url = _localize_service_url(
        os.getenv("MCP_TAVILY_URL"),
        "http://127.0.0.1:8003",
    )

    return Settings(
        market_data_url=market_data_url,
        tavily_url=tavily_url,
        market_data_mcp_url=f"{market_data_url.rstrip('/')}/mcp",
        tavily_mcp_url=f"{tavily_url.rstrip('/')}/mcp",
        request_timeout_seconds=float(os.getenv("HTTP_TIMEOUT_SECONDS", "45")),
        default_stock_period=os.getenv("DEFAULT_STOCK_PERIOD", "3mo"),
        default_indicator_period=os.getenv("DEFAULT_INDICATOR_PERIOD", "6mo"),
        default_news_days=int(os.getenv("DEFAULT_NEWS_DAYS", "14")),
        max_signal_news_items=int(os.getenv("MAX_SIGNAL_NEWS_ITEMS", "5")),
        use_llm_analyzer=os.getenv("USE_LLM_ANALYZER", "1").lower() not in {"0", "false", "no"},
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-5-mini"),
        openai_request_timeout_seconds=float(os.getenv("OPENAI_REQUEST_TIMEOUT_SECONDS", "90")),
        openai_max_output_tokens=int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "5000")),
        openai_reasoning_effort=os.getenv("OPENAI_REASONING_EFFORT", "low"),
        save_analysis_reports=os.getenv("SAVE_ANALYSIS_REPORTS", "1").lower() not in {"0", "false", "no"},
        analysis_report_dir=(ROOT_DIR / os.getenv("ANALYSIS_REPORT_DIR", "artifacts/analysis_reports")).resolve(),
    )
