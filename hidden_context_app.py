"""FastAPI entrypoint for the hidden context discovery agent."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

import uvicorn
from fastapi import FastAPI, Request

from src.context_agent.clients import MarketDataClient, TavilySearchClient
from src.context_agent.config import get_settings
from src.context_agent.llm_analyzer import LLMHiddenContextOrchestrator
from src.context_agent.mcp_bridge import MCPServerBridge
from src.context_agent.models import AnalysisRequest, AnalysisResponse
from src.context_agent.pipeline import HiddenContextOrchestrator


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize shared clients and orchestrator."""
    settings = get_settings()
    market_client = MarketDataClient(settings.market_data_url, settings.request_timeout_seconds)
    tavily_client = TavilySearchClient(settings.tavily_url, settings.request_timeout_seconds)
    market_mcp_bridge = MCPServerBridge(
        server_label="market_data",
        base_url=settings.market_data_url,
        mcp_url=settings.market_data_mcp_url,
        timeout_seconds=settings.request_timeout_seconds,
    )
    tavily_mcp_bridge = MCPServerBridge(
        server_label="tavily",
        base_url=settings.tavily_url,
        mcp_url=settings.tavily_mcp_url,
        timeout_seconds=settings.request_timeout_seconds,
    )
    mcp_start_errors: dict[str, str] = {}
    for label, bridge in (
        ("market_data", market_mcp_bridge),
        ("tavily", tavily_mcp_bridge),
    ):
        try:
            await bridge.start()
        except Exception as exc:
            mcp_start_errors[label] = str(exc)

    app.state.settings = settings
    app.state.market_client = market_client
    app.state.tavily_client = tavily_client
    app.state.market_mcp_bridge = market_mcp_bridge
    app.state.tavily_mcp_bridge = tavily_mcp_bridge
    app.state.mcp_start_errors = mcp_start_errors
    app.state.heuristic_orchestrator = HiddenContextOrchestrator(
        market_client=market_client,
        tavily_client=tavily_client,
        settings=settings,
    )
    app.state.llm_orchestrator = LLMHiddenContextOrchestrator(
        settings=settings,
        bridges=[market_mcp_bridge, tavily_mcp_bridge],
    )
    try:
        yield
    finally:
        await market_client.aclose()
        await tavily_client.aclose()
        await app.state.llm_orchestrator.aclose()
        await market_mcp_bridge.aclose()
        await tavily_mcp_bridge.aclose()


app = FastAPI(
    title="Hidden Context Discovery Agent",
    description=(
        "Collects stock, market-indicator, and news signals; detects tensions; "
        "tests hidden-context hypotheses; and returns actionable structural insight."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health(request: Request) -> dict:
    """Health endpoint with downstream dependency checks."""
    try:
        market_health = await request.app.state.market_mcp_bridge.health()
    except Exception as exc:
        market_health = {"status": "unavailable", "error": str(exc)}

    try:
        tavily_health = await request.app.state.tavily_mcp_bridge.health()
    except Exception as exc:
        tavily_health = {"status": "unavailable", "error": str(exc)}

    overall_status = (
        "healthy"
        if market_health.get("status") == "healthy" and tavily_health.get("status") == "healthy"
        else "degraded"
    )
    return {
        "status": overall_status,
        "app": request.app.state.settings.app_name,
        "analysis_engine": {
            "preferred": "llm_mcp" if request.app.state.settings.use_llm_analyzer else "heuristic",
            "llm_configured": bool(request.app.state.llm_orchestrator.available),
            "llm_ready": bool(
                request.app.state.llm_orchestrator.available and not request.app.state.mcp_start_errors
            ),
            "llm_model": request.app.state.settings.openai_model,
            "mcp_start_errors": request.app.state.mcp_start_errors,
        },
        "dependencies": {
            "market_data_server": market_health,
            "tavily_server": tavily_health,
        },
    }


@app.get("/indicators")
async def indicators(request: Request) -> dict:
    """Return the available indicator catalog from market_data_server."""
    catalog = await request.app.state.market_client.get_indicator_catalog()
    return {"count": len(catalog), "items": catalog}


@app.post("/analyze", response_model=AnalysisResponse)
async def analyze(request_body: AnalysisRequest, request: Request) -> AnalysisResponse:
    """Run the hidden-context discovery pipeline."""
    llm_orchestrator = request.app.state.llm_orchestrator
    heuristic_orchestrator = request.app.state.heuristic_orchestrator

    if llm_orchestrator.available and not request.app.state.mcp_start_errors:
        try:
            return await llm_orchestrator.analyze(request_body)
        except Exception as exc:
            fallback_response = await heuristic_orchestrator.analyze(request_body)
            fallback_response.diagnostics["analysis_engine"] = "heuristic_fallback"
            fallback_response.diagnostics["llm_error"] = str(exc)
            fallback_response.diagnostics["llm_model"] = request.app.state.settings.openai_model
            return fallback_response

    response = await heuristic_orchestrator.analyze(request_body)
    response.diagnostics["analysis_engine"] = "heuristic"
    if request.app.state.mcp_start_errors:
        response.diagnostics["mcp_start_errors"] = request.app.state.mcp_start_errors
    return response


if __name__ == "__main__":
    uvicorn.run("hidden_context_app:app", host="0.0.0.0", port=8000, reload=False)
