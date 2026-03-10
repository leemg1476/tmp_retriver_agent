"""Unit coverage for LLM analyzer report normalization and local artifact storage."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.context_agent.config import Settings
from src.context_agent.llm_analyzer import LLMHiddenContextOrchestrator
from src.context_agent.models import (
    AnalysisRequest,
    FinalInsight,
    Hypothesis,
    HypothesisTest,
    LLMAnalysisPayload,
    LLMFollowUpPlan,
    PropagationPath,
    Tension,
    WeakLink,
)


class FakeBridge:
    """Minimal async bridge stub for deterministic tool calls."""

    def __init__(self, server_label: str, payloads: dict[str, Any]) -> None:
        self.server_label = server_label
        self.payloads = payloads

    def prefixed_tool_name(self, tool_name: str) -> str:
        return f"{self.server_label}__{tool_name}"

    async def call_prefixed_tool(self, prefixed_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        tool_name = prefixed_name.split("__", maxsplit=1)[1]
        payload = self.payloads[tool_name]
        if callable(payload):
            return payload(arguments)
        return payload


class FakeResponse:
    """Lightweight stand-in for an OpenAI parsed response."""

    def __init__(self, response_id: str, output_parsed: Any) -> None:
        self.id = response_id
        self.output_parsed = output_parsed

    def model_dump(self, mode: str = "json") -> dict[str, Any]:
        return {
            "id": self.id,
            "output_parsed": self.output_parsed.model_dump(mode=mode),
        }


class FakeResponsesAPI:
    """Return queued parsed responses in call order."""

    def __init__(self, queued: list[FakeResponse]) -> None:
        self.queued = queued

    async def parse(self, **_: Any) -> FakeResponse:
        if not self.queued:
            raise AssertionError("No fake response is queued.")
        return self.queued.pop(0)


class FakeOpenAI:
    """Expose the subset of the OpenAI client used by the orchestrator."""

    def __init__(self, queued: list[FakeResponse]) -> None:
        self.responses = FakeResponsesAPI(queued)

    async def close(self) -> None:
        return None


def _market_payloads() -> dict[str, Any]:
    return {
        "get_company_financials": {
            "symbol": "AAPL",
            "company_name": "Apple Inc.",
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "market_cap": "$3.2T",
            "pe_ratio": 31.4,
            "last_updated": "2026-03-10T00:00:00Z",
        },
        "get_stock_price": {
            "symbol": "AAPL",
            "price": 219.15,
            "change_percent": 1.72,
            "currency": "USD",
            "timestamp": "2026-03-10T00:00:00Z",
        },
        "get_stock_timeseries": {
            "symbol": "AAPL",
            "period": "3mo",
            "snapshot": {
                "latest_close": 219.15,
                "change_percent": 1.72,
                "return_5d": 4.2,
                "return_20d": 7.9,
                "return_60d": 10.8,
                "volume_ratio_20d": 1.18,
                "as_of": "2026-03-10",
            },
            "timestamp": "2026-03-10T00:00:00Z",
        },
        "get_market_indicators": {
            "data": {
                "us_nasdaq_index": {
                    "value": 18340,
                    "change_pct": 0.8,
                    "window_change_pct": 6.2,
                    "position_in_window_pct": 84.0,
                    "as_of": "2026-03-10",
                    "source": "stub",
                    "frequency": "daily",
                    "description": "Nasdaq Composite",
                    "unit_hint": "index",
                },
                "vix": {
                    "value": 16.2,
                    "change_pct": -3.1,
                    "window_change_pct": -8.5,
                    "position_in_window_pct": 31.0,
                    "as_of": "2026-03-10",
                    "source": "stub",
                    "frequency": "daily",
                    "description": "Volatility Index",
                    "unit_hint": "index",
                },
                "treasury_10y": {
                    "value": 4.22,
                    "change_pct": 0.4,
                    "window_change_pct": 1.1,
                    "position_in_window_pct": 52.0,
                    "as_of": "2026-03-10",
                    "source": "stub",
                    "frequency": "daily",
                    "description": "US 10Y Treasury",
                    "unit_hint": "%",
                },
                "gold": {
                    "value": 2145,
                    "change_pct": 0.2,
                    "window_change_pct": 2.4,
                    "position_in_window_pct": 63.0,
                    "as_of": "2026-03-10",
                    "source": "stub",
                    "frequency": "daily",
                    "description": "Gold",
                    "unit_hint": "USD",
                },
            }
        },
    }


def _tavily_payload(arguments: dict[str, Any]) -> dict[str, Any]:
    query = arguments["query"]
    return {
        "query": query,
        "results": [
            {
                "title": 'Apple sees demandâ\x80\x91led rebound after analyst â\x80\x9cupgradeâ\x80\x9d',
                "content": "Channel checks point to better iPhone demandâ\x80\x94but valuation remains debated.",
                "url": f"https://example.com/{abs(hash(query))}",
                "score": 0.87,
                "published_date": "2026-03-09",
            }
        ],
    }


def _fake_settings(tmp_path: Path) -> Settings:
    return Settings(
        market_data_url="http://127.0.0.1:8001",
        tavily_url="http://127.0.0.1:8003",
        market_data_mcp_url="http://127.0.0.1:8001/mcp",
        tavily_mcp_url="http://127.0.0.1:8003/mcp",
        use_llm_analyzer=True,
        openai_api_key="test-key",
        save_analysis_reports=True,
        analysis_report_dir=tmp_path,
    )


@pytest.mark.asyncio
async def test_llm_analyzer_saves_raw_and_free_text_reports_locally(tmp_path: Path) -> None:
    """The analyzer should save raw LLM payloads plus a cleaned free-text report."""
    final_payload = LLMAnalysisPayload(
        important_signal_ids=["stock_price", "news_exploratory_1"],
        tensions=[
            Tension(
                tension_id="t1",
                signals_involved=["stock_price", "news_exploratory_1"],
                description="Headline strength vs valuationâ\x80\x91sensitive setup",
                tension_type="anomaly",
                interesting_because="The move may depend on analyst â\x80\x9cflowâ\x80\x9d more than demand confirmation.",
                priority=0.82,
            )
        ],
        hypotheses=[
            Hypothesis(
                hypothesis_id="h1",
                statement="Momentum is being carried by analyst â\x80\x9cupgradeâ\x80\x9d sentiment.",
                explains=["stock_price"],
                supporting_logic="Demandâ\x80\x91linked headlines improved sentiment before hard data confirmed the move.",
                support_needed=["Next earnings guidance"],
                refutation_signals=["Channel demand weakens"],
                priority=0.8,
                status="supported",
                hypothesis_family="positioning",
            )
        ],
        hypothesis_tests=[
            HypothesisTest(
                hypothesis_id="h1",
                status="supported",
                confidence=0.76,
                targeted_queries=["apple demandâ\x80\x91led rebound analyst upgrade"],
                supporting_evidence=["Multiple articles cited channel demandâ\x80\x94not just macro relief."],
                refuting_evidence=[],
                unresolved_gaps=["Need sell-through confirmation"],
            )
        ],
        weak_links=[
            WeakLink(
                weak_link_id="w1",
                description="The setup still needs clean demand validationâ\x80\x94not only revisions.",
                related_hypothesis_id="h1",
                why_fragile="A weak channel read could quickly unwind the narrative.",
                threshold_candidates=["Next guidance disappoints"],
                impact_if_triggered="The stock could lose its sentiment premium.",
                confidence=0.71,
            )
        ],
        propagation_paths=[
            PropagationPath(
                path_id="p1",
                trigger="Guidance confirms demand",
                first_order_effect="AAPL keeps its premium multiple",
                second_order_effect="Suppliers and adjacent hardware names re-rate higher",
                downstream_targets=["AAPL", "suppliers"],
                time_horizon="short",
                confidence=0.74,
            )
        ],
        final_insight=FinalInsight(
            surface_summary="AAPL has outperformed with positive headlines.",
            hidden_context="A sentimentâ\x80\x91heavy rebound is running ahead of hard demand proof.",
            best_explanation="Analyst revisions and channel optimism are supporting the move before broad confirmation.",
            weakest_point="The thesis breaks if actual sell-through fails to match the upgraded tone.",
            trigger_conditions=["Guidance confirms demand", "Channel checks stay firm"],
            propagation_path=["Guidance holds", "Sentiment stays constructive"],
            monitor_next=["AAPL earnings", "iPhone sell-through", "Analyst revisions"],
            confidence_level="medium",
            invalidators=["Demand slips back below expectations"],
        ),
        narrative="Best current inference: A sentimentâ\x80\x91heavy rebound is running ahead of hard demand proof.",
        report_text=(
            "## Summary\n"
            "A sentimentâ\x80\x91heavy rebound is running ahead of hard demand proof.\n\n"
            "## Evidence\n"
            "Analyst â\x80\x9cupgradesâ\x80\x9d and channel checks improved tone, but confirmation still matters.\n\n"
            "## What To Monitor\n"
            "AAPL earnings; iPhone sell-through; analyst revisions"
        ),
    )
    orchestrator = LLMHiddenContextOrchestrator(
        settings=_fake_settings(tmp_path),
        bridges=[
            FakeBridge("market_data", _market_payloads()),
            FakeBridge("tavily", {"search": _tavily_payload}),
        ],
    )
    orchestrator.client = FakeOpenAI(
        [
            FakeResponse(
                "resp-follow-up",
                LLMFollowUpPlan(
                    leading_hypotheses=["Demandâ\x80\x91driven momentum"],
                    targeted_queries=["Apple demandâ\x80\x91led rebound analyst upgrade"],
                ),
            ),
            FakeResponse("resp-final", final_payload),
        ]
    )

    response = await orchestrator.analyze(
        AnalysisRequest(
            symbol="AAPL",
            stock_period="3mo",
            indicator_period="6mo",
            news_days=14,
            max_news_results=4,
        )
    )

    assert "â" not in response.final_insight.hidden_context
    assert "â" not in response.report_text
    assert response.report_text.startswith("## Summary")
    assert response.diagnostics["local_report_dir"]
    report_dir = Path(response.diagnostics["local_report_dir"])
    assert report_dir.exists()

    expected_files = {Path(path).name for path in response.diagnostics["local_report_files"]}
    assert "analysis_response.json" in expected_files
    assert "analysis_report.md" in expected_files
    assert "final_llm_response_raw.json" in expected_files

    raw_response = json.loads((report_dir / "final_llm_response_raw.json").read_text(encoding="utf-8"))
    assert "â" in json.dumps(raw_response, ensure_ascii=False)

    saved_report = (report_dir / "analysis_report.md").read_text(encoding="utf-8")
    assert "â" not in saved_report
    assert "sentiment-heavy rebound" in saved_report.lower()
