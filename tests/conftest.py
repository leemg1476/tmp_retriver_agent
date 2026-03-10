"""Shared pytest fixtures for hidden_context_app."""

from __future__ import annotations

from datetime import date, timedelta
import os
from pathlib import Path
import sys
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient


ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

os.environ.setdefault("USE_LLM_ANALYZER", "0")

from hidden_context_app import app
from src.context_agent.clients import MarketDataClient, TavilySearchClient
from src.context_agent.config import get_settings
from src.context_agent.mcp_bridge import MCPServerBridge


def _series(values: list[float], start: date = date(2026, 2, 1)) -> dict[str, float]:
    """Build a deterministic date/value mapping."""
    return {
        (start + timedelta(days=index)).isoformat(): float(value)
        for index, value in enumerate(values)
    }


def _linear_series(start: float, end: float, points: int = 25) -> dict[str, float]:
    """Create a linearly interpolated series."""
    if points <= 1:
        return _series([end])
    step = (end - start) / (points - 1)
    return _series([start + step * idx for idx in range(points)])


def _snapshot_from_series(series: dict[str, float], description: str) -> dict[str, Any]:
    """Convert a raw series into the snapshot format used by the app."""
    sorted_items = sorted(series.items())
    last_date, last_value = sorted_items[-1]
    prev_value = sorted_items[-2][1] if len(sorted_items) > 1 else last_value
    return {
        "value": round(last_value, 4),
        "previous_value": round(prev_value, 4),
        "change": round(last_value - prev_value, 4),
        "change_pct": round(((last_value - prev_value) / prev_value) * 100, 4) if prev_value else None,
        "as_of": last_date,
        "source": "stub",
        "frequency": "daily",
        "description": description,
    }


def _indicator_payload(
    indicators: list[str],
    overrides: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """Build a market_data_server-style indicator payload."""
    daily_timeseries: dict[str, dict[str, float]] = {}
    snapshot_values: dict[str, dict[str, Any]] = {}

    for indicator in indicators:
        series = overrides.get(indicator) or _linear_series(100.0, 102.0)
        daily_timeseries[indicator] = series
        snapshot_values[indicator] = _snapshot_from_series(series, f"Stub snapshot for {indicator}")

    return {
        "metadata": {
            "timestamp": "2026-03-10T00:00:00Z",
            "period": "6mo",
            "requested_indicators": indicators,
            "successful_indicators": indicators,
            "failed_indicators": None,
            "business_days_count": len(next(iter(daily_timeseries.values()))) if daily_timeseries else 0,
            "indicator_metadata": {
                indicator: {
                    "source": "stub",
                    "frequency": "daily",
                    "description": f"Stub description for {indicator}",
                }
                for indicator in indicators
            },
        },
        "snapshot_values": snapshot_values,
        "timeseries": {
            "daily": daily_timeseries,
            "monthly": {},
            "quarterly": {},
            "quaterly": {},
        },
    }


@pytest.fixture
def stub_catalog() -> list[dict[str, str]]:
    """Stub indicator catalog exposed by /indicators."""
    return [
        {"indicator_code": "vix", "description": "Volatility index"},
        {"indicator_code": "us_snp500_index", "description": "S&P 500 index"},
        {"indicator_code": "kr_usdkrw", "description": "USD/KRW exchange rate"},
    ]


@pytest.fixture
def stub_market_payloads() -> dict[str, Any]:
    """Scenario-specific payloads keyed by symbol or indicator selection."""
    return {
        "company_financials": {
            "CVX": {
                "symbol": "CVX",
                "company_name": "Chevron Corporation",
                "sector": "Energy",
                "industry": "Oil & Gas Integrated",
                "market_cap": "$290.00B",
                "pe_ratio": 14.2,
                "last_updated": "2026-03-10T00:00:00Z",
            },
            "JPM": {
                "symbol": "JPM",
                "company_name": "JPMorgan Chase & Co.",
                "sector": "Financial Services",
                "industry": "Banks - Diversified",
                "market_cap": "$540.00B",
                "pe_ratio": 12.7,
                "last_updated": "2026-03-10T00:00:00Z",
            },
            "005930.KS": {
                "symbol": "005930.KS",
                "company_name": "Samsung Electronics",
                "sector": "Technology",
                "industry": "Consumer Electronics",
                "market_cap": "$380.00B",
                "pe_ratio": 16.1,
                "last_updated": "2026-03-10T00:00:00Z",
            },
        },
        "stock_price": {
            "CVX": {
                "symbol": "CVX",
                "price": 171.25,
                "change": 3.85,
                "change_percent": 2.30,
                "timestamp": "2026-03-10T00:00:00Z",
                "currency": "USD",
            },
            "JPM": {
                "symbol": "JPM",
                "price": 232.80,
                "change": 2.90,
                "change_percent": 1.26,
                "timestamp": "2026-03-10T00:00:00Z",
                "currency": "USD",
            },
            "005930.KS": {
                "symbol": "005930.KS",
                "price": 71900,
                "change": -2100,
                "change_percent": -2.84,
                "timestamp": "2026-03-10T00:00:00Z",
                "currency": "KRW",
            },
        },
        "stock_timeseries": {
            "CVX": {
                "symbol": "CVX",
                "period": "3mo",
                "interval": "1d",
                "currency": "USD",
                "snapshot": {
                    "latest_close": 171.25,
                    "previous_close": 168.10,
                    "change": 3.15,
                    "change_percent": 1.87,
                    "return_5d": 7.8,
                    "return_20d": 18.4,
                    "return_60d": 24.7,
                    "latest_volume": 9050000,
                    "avg_volume_20d": 6500000,
                    "volume_ratio_20d": 1.39,
                    "as_of": "2026-03-10",
                    "points": 25,
                },
                "timeseries": {
                    "close": _linear_series(145.0, 171.25),
                    "volume": _linear_series(6200000, 9050000),
                },
                "timestamp": "2026-03-10T00:00:00Z",
            },
            "JPM": {
                "symbol": "JPM",
                "period": "3mo",
                "interval": "1d",
                "currency": "USD",
                "snapshot": {
                    "latest_close": 232.80,
                    "previous_close": 229.90,
                    "change": 2.90,
                    "change_percent": 1.26,
                    "return_5d": 5.4,
                    "return_20d": 6.0,
                    "return_60d": 10.1,
                    "latest_volume": 12000000,
                    "avg_volume_20d": 9800000,
                    "volume_ratio_20d": 1.22,
                    "as_of": "2026-03-10",
                    "points": 25,
                },
                "timeseries": {
                    "close": _linear_series(219.6, 232.8),
                    "volume": _linear_series(9200000, 12000000),
                },
                "timestamp": "2026-03-10T00:00:00Z",
            },
            "005930.KS": {
                "symbol": "005930.KS",
                "period": "3mo",
                "interval": "1d",
                "currency": "KRW",
                "snapshot": {
                    "latest_close": 71900,
                    "previous_close": 75300,
                    "change": -3400,
                    "change_percent": -4.52,
                    "return_5d": -6.8,
                    "return_20d": -14.2,
                    "return_60d": -8.4,
                    "latest_volume": 22500000,
                    "avg_volume_20d": 9800000,
                    "volume_ratio_20d": 2.30,
                    "as_of": "2026-03-10",
                    "points": 25,
                },
                "timeseries": {
                    "close": _linear_series(83800, 71900),
                    "volume": _linear_series(8900000, 22500000),
                },
                "timestamp": "2026-03-10T00:00:00Z",
            },
        },
    }


@pytest.fixture
def stub_indicator_payload_factory() -> Any:
    """Return a factory that builds scenario-specific indicator payloads."""

    def _factory(indicators: list[str]) -> dict[str, Any]:
        if "korea_kospi_index" in indicators or "kr_usdkrw" in indicators:
            overrides = {
                "korea_kospi_index": _linear_series(100.0, 96.0),
                "korea_kosdaq_index": _linear_series(100.0, 95.5),
                "vix": _linear_series(18.0, 23.2),
                "us_hy_oas": _linear_series(3.7, 4.1),
                "usd_krw": _linear_series(1360.0, 1412.0),
                "kr_usdkrw": _linear_series(1362.0, 1415.0),
                "kr_base_rate": _linear_series(3.0, 3.0),
                "kr_ktb_10y": _linear_series(3.1, 3.35),
                "kr_exports": _linear_series(100.0, 98.0),
                "kr_cpi_headline": _linear_series(100.0, 101.8),
            }
            return _indicator_payload(indicators, overrides)

        if "us_energy_sector_etf" in indicators:
            overrides = {
                "us_snp500_index": _linear_series(100.0, 105.0),
                "vix": _linear_series(14.2, 14.8),
                "us_hy_oas": _linear_series(3.30, 3.35),
                "usd_krw": _linear_series(1310.0, 1301.0),
                "treasury_10y": _linear_series(4.05, 4.10),
                "gold": _linear_series(100.0, 101.0),
                "crude_oil": _linear_series(100.0, 107.0),
                "us_energy_sector_etf": _linear_series(100.0, 112.0),
            }
            return _indicator_payload(indicators, overrides)

        overrides = {
            "us_snp500_index": _linear_series(100.0, 104.0),
            "vix": _linear_series(14.5, 14.9),
            "us_hy_oas": _linear_series(3.20, 3.25),
            "usd_krw": _linear_series(1305.0, 1308.0),
            "us_financial_sector_etf": _linear_series(100.0, 103.0),
        }
        return _indicator_payload(indicators, overrides)

    return _factory


@pytest.fixture
def stub_news_payloads() -> dict[str, list[dict[str, Any]]]:
    """Representative news datasets for the analysis scenarios."""
    return {
        "chevron_positive": [
            {
                "title": "Chevron beats estimates as contract wins support strong demand",
                "content": "Chevron posted a beat and highlighted strong demand, contract wins, and improved guidance.",
                "url": "https://example.com/chevron-1",
                "score": 0.91,
                "published_date": "2026-03-09",
            },
            {
                "title": "Analysts upgrade Chevron after record project execution",
                "content": "Upgrade notes cited record project execution, partnership leverage, and resilient order growth.",
                "url": "https://example.com/chevron-2",
                "score": 0.88,
                "published_date": "2026-03-08",
            },
            {
                "title": "Chevron secures partnership and approval for expansion",
                "content": "The company secured a partnership and approval that could support another leg of growth.",
                "url": "https://example.com/chevron-3",
                "score": 0.84,
                "published_date": "2026-03-07",
            },
            {
                "title": "Energy investors cite Chevron contract momentum",
                "content": "Investors pointed to contract momentum and sustained demand as a positive setup.",
                "url": "https://example.com/chevron-4",
                "score": 0.82,
                "published_date": "2026-03-06",
            },
        ],
        "jpm_negative": [
            {
                "title": "JPMorgan faces investigation concerns despite recent rally",
                "content": "Investors flagged investigation and lawsuit risk even as the stock continued to rally.",
                "url": "https://example.com/jpm-1",
                "score": 0.76,
                "published_date": "2026-03-09",
            },
            {
                "title": "Analysts warn on valuation as momentum outruns headline risk",
                "content": "The note highlighted valuation, momentum, and expectations as the stock rally extended.",
                "url": "https://example.com/jpm-2",
                "score": 0.74,
                "published_date": "2026-03-08",
            },
            {
                "title": "JPMorgan traders watch crowded rally and rising expectations",
                "content": "The stock's momentum trade looked crowded even with lingering downgrade and investigation chatter.",
                "url": "https://example.com/jpm-3",
                "score": 0.72,
                "published_date": "2026-03-07",
            },
            {
                "title": "Narrative risk remains as investors debate multiple expansion",
                "content": "Investors debated whether expectations and multiple expansion had moved ahead of fundamentals.",
                "url": "https://example.com/jpm-4",
                "score": 0.71,
                "published_date": "2026-03-06",
            },
        ],
        "jpm_positioning_support": [
            {
                "title": "Momentum and valuation expectations drive JPMorgan rally",
                "content": "The rally was framed as a valuation and momentum move driven by expectations.",
                "url": "https://example.com/jpm-support-1",
                "score": 0.80,
                "published_date": "2026-03-09",
            },
            {
                "title": "Crowded financial rally tests multiple expansion thesis",
                "content": "A crowded rally and stretched multiple left investors watching expectations closely.",
                "url": "https://example.com/jpm-support-2",
                "score": 0.78,
                "published_date": "2026-03-08",
            },
            {
                "title": "Narrative traders cite momentum over fresh fundamentals",
                "content": "The latest advance leaned on momentum and narrative expectations more than new fundamentals.",
                "url": "https://example.com/jpm-support-3",
                "score": 0.76,
                "published_date": "2026-03-07",
            },
        ],
        "samsung_macro": [
            {
                "title": "Samsung outlook darkens as macro rates and FX pressure build",
                "content": "Macro uncertainty, rates, FX weakness, and tariff risk raised concern about near-term demand.",
                "url": "https://example.com/samsung-1",
                "score": 0.86,
                "published_date": "2026-03-09",
            },
            {
                "title": "Credit markets signal slowdown for Korea tech exporters",
                "content": "Credit and yield indicators pointed to a broader slowdown and weaker export inventory cycle.",
                "url": "https://example.com/samsung-2",
                "score": 0.83,
                "published_date": "2026-03-08",
            },
            {
                "title": "Analysts cite uncertainty and macro risk in Samsung demand outlook",
                "content": "Analysts discussed uncertainty, macro risk, and inventory adjustments across the supply chain.",
                "url": "https://example.com/samsung-3",
                "score": 0.81,
                "published_date": "2026-03-07",
            },
            {
                "title": "KRW weakness and rates leave exporters exposed",
                "content": "FX and rates remained the dominant variables for exporters as the market turned risk-off.",
                "url": "https://example.com/samsung-4",
                "score": 0.79,
                "published_date": "2026-03-06",
            },
        ],
    }


@pytest.fixture
def stubbed_downstreams(
    monkeypatch: pytest.MonkeyPatch,
    stub_catalog: list[dict[str, str]],
    stub_market_payloads: dict[str, Any],
    stub_indicator_payload_factory: Any,
    stub_news_payloads: dict[str, list[dict[str, Any]]],
) -> None:
    """Patch downstream MCP clients with deterministic async stubs."""

    async def fake_market_health(self: MarketDataClient) -> dict[str, Any]:
        return {"status": "healthy", "server": "Market Data MCP"}

    async def fake_tavily_health(self: TavilySearchClient) -> dict[str, Any]:
        return {"status": "healthy", "server": "Tavily MCP"}

    async def fake_bridge_start(self: MCPServerBridge) -> None:
        self._connected = True
        self._tool_index = {}
        self._prefixed_to_original = {}

    async def fake_bridge_close(self: MCPServerBridge) -> None:
        self._connected = False

    async def fake_bridge_health(self: MCPServerBridge) -> dict[str, Any]:
        if self.server_label == "market_data":
            return {"status": "healthy", "server": "Market Data MCP"}
        return {"status": "healthy", "server": "Tavily MCP"}

    async def fake_get_indicator_catalog(self: MarketDataClient) -> list[dict[str, str]]:
        return stub_catalog

    async def fake_get_company_financials(self: MarketDataClient, symbol: str) -> dict[str, Any]:
        return stub_market_payloads["company_financials"][symbol]

    async def fake_get_stock_price(self: MarketDataClient, symbol: str) -> dict[str, Any]:
        return stub_market_payloads["stock_price"][symbol]

    async def fake_get_stock_timeseries(
        self: MarketDataClient,
        symbol: str,
        period: str = "3mo",
        interval: str = "1d",
    ) -> dict[str, Any]:
        return stub_market_payloads["stock_timeseries"][symbol]

    async def fake_get_indicator_timeseries(
        self: MarketDataClient,
        indicators: list[str],
        period: str = "6mo",
    ) -> dict[str, Any]:
        return stub_indicator_payload_factory(indicators)

    async def fake_search_news(
        self: TavilySearchClient,
        query: str,
        max_results: int = 6,
        days: int = 14,
        topic: str = "news",
        search_depth: str = "advanced",
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> dict[str, Any]:
        lowered = query.lower()
        if "chevron" in lowered:
            results = stub_news_payloads["chevron_positive"]
        elif "jpmorgan" in lowered or "jpm " in f"{lowered} ":
            if "valuation momentum expectations" in lowered:
                results = stub_news_payloads["jpm_positioning_support"]
            else:
                results = stub_news_payloads["jpm_negative"]
        elif "samsung" in lowered:
            results = stub_news_payloads["samsung_macro"]
        else:
            results = []
        return {"query": query, "results": results[:max_results]}

    monkeypatch.setattr(MarketDataClient, "health", fake_market_health)
    monkeypatch.setattr(TavilySearchClient, "health", fake_tavily_health)
    monkeypatch.setattr(MarketDataClient, "get_indicator_catalog", fake_get_indicator_catalog)
    monkeypatch.setattr(MarketDataClient, "get_company_financials", fake_get_company_financials)
    monkeypatch.setattr(MarketDataClient, "get_stock_price", fake_get_stock_price)
    monkeypatch.setattr(MarketDataClient, "get_stock_timeseries", fake_get_stock_timeseries)
    monkeypatch.setattr(MarketDataClient, "get_indicator_timeseries", fake_get_indicator_timeseries)
    monkeypatch.setattr(TavilySearchClient, "search_news", fake_search_news)
    monkeypatch.setattr(MCPServerBridge, "start", fake_bridge_start)
    monkeypatch.setattr(MCPServerBridge, "aclose", fake_bridge_close)
    monkeypatch.setattr(MCPServerBridge, "health", fake_bridge_health)


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """Placeholder auth fixture for future secured endpoints."""
    return {}


@pytest_asyncio.fixture
async def client(stubbed_downstreams: None) -> AsyncClient:
    """Async FastAPI test client with lifespan enabled."""
    get_settings.cache_clear()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as test_client:
            yield test_client


@pytest_asyncio.fixture
async def real_client() -> AsyncClient:
    """Async FastAPI test client that uses real downstream services."""
    get_settings.cache_clear()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as test_client:
            yield test_client
