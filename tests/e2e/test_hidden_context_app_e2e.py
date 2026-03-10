"""E2E coverage for hidden_context_app."""

from __future__ import annotations

import pytest


pytestmark = [pytest.mark.e2e, pytest.mark.asyncio]


async def test_smoke_endpoints_report_stubbed_dependency_state(client) -> None:
    """Health and indicator catalog should be reachable through the top-level app."""
    health_response = await client.get("/health")
    assert health_response.status_code == 200
    health_payload = health_response.json()
    assert health_payload["status"] == "healthy"
    assert health_payload["dependencies"]["market_data_server"]["status"] == "healthy"
    assert health_payload["dependencies"]["tavily_server"]["status"] == "healthy"

    indicator_response = await client.get("/indicators")
    assert indicator_response.status_code == 200
    indicator_payload = indicator_response.json()
    assert indicator_payload["count"] == 3
    assert indicator_payload["items"][0]["indicator_code"] == "vix"


async def test_analyze_energy_stock_returns_company_specific_strength_view(client) -> None:
    """Positive company-specific news plus outperformance should surface the strength hypothesis."""
    response = await client.post(
        "/analyze",
        json={
            "symbol": "CVX",
            "stock_period": "3mo",
            "indicator_period": "6mo",
            "news_days": 14,
            "max_news_results": 4,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["final_insight"]["confidence_level"] == "medium"
    assert "idiosyncratic catalyst" in payload["final_insight"]["hidden_context"].lower()
    assert payload["report_text"].strip()
    assert any(
        hypothesis["hypothesis_id"] == "company_specific_strength" and hypothesis["status"] == "supported"
        for hypothesis in payload["hypotheses"]
    )
    assert payload["weak_links"][0]["related_hypothesis_id"] == "company_specific_strength"
    assert payload["diagnostics"]["news_summary"]["bias"] == "positive"


async def test_analyze_financial_stock_detects_positioning_ahead_of_confirmation(client) -> None:
    """Negative news with resilient price action should map to a positioning-style hidden context."""
    response = await client.post(
        "/analyze",
        json={
            "symbol": "JPM",
            "stock_period": "3mo",
            "indicator_period": "6mo",
            "news_days": 14,
            "max_news_results": 4,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["final_insight"]["confidence_level"] == "medium"
    assert "positioning" in payload["final_insight"]["hidden_context"].lower()
    assert payload["report_text"].strip()
    assert any(
        hypothesis["hypothesis_id"] == "positioning_ahead_of_confirmation"
        and hypothesis["status"] == "supported"
        for hypothesis in payload["hypotheses"]
    )
    assert payload["diagnostics"]["news_summary"]["bias"] == "negative"
    assert payload["propagation_paths"][0]["path_id"] == "positioning_path"


async def test_analyze_korean_stock_detects_macro_regime_pressure(client) -> None:
    """Cross-asset stress on a Korean equity should surface the macro-regime branch."""
    response = await client.post(
        "/analyze",
        json={
            "symbol": "005930",
            "stock_period": "3mo",
            "indicator_period": "6mo",
            "news_days": 14,
            "max_news_results": 4,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["input"]["symbol"] == "005930"
    assert payload["diagnostics"]["symbol"] == "005930.KS"
    assert payload["final_insight"]["confidence_level"] == "high"
    assert "macro risk regime" in payload["final_insight"]["hidden_context"].lower()
    assert payload["report_text"].strip()
    assert any(
        hypothesis["hypothesis_id"] == "macro_regime_pressure" and hypothesis["status"] == "supported"
        for hypothesis in payload["hypotheses"]
    )
    assert "vix" in [item.lower() for item in payload["final_insight"]["monitor_next"]]
