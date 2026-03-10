"""HTTP clients for the existing market data and Tavily MCP-style servers."""

from __future__ import annotations

import json
from typing import Any

import httpx


class MCPToolError(RuntimeError):
    """Raised when an MCP-style tool call fails."""


class MCPToolClient:
    """Thin client for the `/call-tool` endpoints exposed by local services."""

    def __init__(self, base_url: str, timeout_seconds: float = 45.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=timeout_seconds)

    async def aclose(self) -> None:
        """Close underlying HTTP resources."""
        await self._client.aclose()

    async def health(self) -> dict[str, Any]:
        """Return health payload from the downstream service."""
        response = await self._client.get("/health")
        response.raise_for_status()
        return response.json()

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        """Call an MCP-like tool endpoint and decode the JSON string payload."""
        response = await self._client.post(
            "/call-tool",
            json={"name": name, "arguments": arguments or {}},
        )
        response.raise_for_status()
        payload = response.json()
        content = payload.get("content") or []
        if not content:
            return payload

        text = content[0].get("text", "")
        if not text:
            return payload

        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise MCPToolError(f"Failed to decode tool response for {name}: {exc}") from exc


class MarketDataClient(MCPToolClient):
    """Typed wrapper for the market data service."""

    async def get_stock_price(self, symbol: str) -> dict[str, Any]:
        return await self.call_tool("get_stock_price", {"symbol": symbol})

    async def get_stock_timeseries(
        self,
        symbol: str,
        period: str = "3mo",
        interval: str = "1d",
    ) -> dict[str, Any]:
        return await self.call_tool(
            "get_stock_timeseries",
            {"symbol": symbol, "period": period, "interval": interval},
        )

    async def get_company_financials(self, symbol: str) -> dict[str, Any]:
        return await self.call_tool("get_company_financials", {"symbol": symbol})

    async def get_indicator_catalog(self) -> list[dict[str, str]]:
        return await self.call_tool("get_micro_indicator_info_list")

    async def get_indicator_timeseries(
        self,
        indicators: list[str],
        period: str = "6mo",
    ) -> dict[str, Any]:
        return await self.call_tool(
            "get_micro_indicator_timeseries",
            {
                "indicators": indicators,
                "period": period,
                "include_raw_timeseries": True,
            },
        )


class TavilySearchClient(MCPToolClient):
    """Typed wrapper for the Tavily service."""

    async def search_news(
        self,
        query: str,
        max_results: int = 6,
        days: int = 14,
        topic: str = "news",
        search_depth: str = "advanced",
        include_domains: list[str] | None = None,
        exclude_domains: list[str] | None = None,
    ) -> dict[str, Any]:
        return await self.call_tool(
            "search",
            {
                "query": query,
                "search_depth": search_depth,
                "max_results": max_results,
                "topic": topic,
                "days": days,
                "include_domains": include_domains,
                "exclude_domains": exclude_domains,
            },
        )
