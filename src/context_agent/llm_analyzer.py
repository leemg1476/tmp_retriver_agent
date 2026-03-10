"""LLM-assisted hidden-context analyzer using controlled MCP data collection."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import unicodedata

from openai import AsyncOpenAI

from src.context_agent.config import Settings
from src.context_agent.mcp_bridge import MCPServerBridge
from src.context_agent.models import (
    AnalysisRequest,
    AnalysisResponse,
    LLMAnalysisPayload,
    LLMFollowUpPlan,
    Signal,
    SignalBundle,
)
from src.context_agent.pipeline import is_korean_symbol, normalize_symbol, summarize_news


def utc_now() -> str:
    """Return a UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


FOLLOW_UP_SYSTEM_PROMPT = """
You plan targeted validation retrieval for a hidden-context stock analysis.
Return at most 2 short search queries that best validate or refute the leading hidden-context hypotheses.
Prefer company-specific angles such as earnings, guidance, demand, pricing, regulation, supply chain, product cycle, or analyst revisions.
Use a macro query only if the evidence strongly points to regime pressure.
Return strict JSON only.
""".strip()


ANALYSIS_SYSTEM_PROMPT = """
You are the Hidden Context Discovery Agent.
Infer latent structure behind visible stock, indicator, and news signals using only the supplied evidence.
Select up to 8 `important_signal_ids`.
Return at most 2 tensions, 2 hypotheses, 2 hypothesis_tests, 2 weak_links, and 2 propagation_paths.
Keep structured free-text fields short, keep `narrative` to 2 sentences maximum, and add `report_text` as a concise markdown report with short sections.
Keep `report_text` under 220 words and return strict JSON only.
Confidence must be one of: low, medium, high.
Hypothesis status must be one of: candidate, supported, weak, rejected, unresolved.
Tension type must be one of: contradiction, anomaly, unexpected_cooccurrence, missing_link, timing_mismatch, other.
Time horizon must be one of: immediate, short, medium, long.
""".strip()


INDICATOR_PRIORITY = [
    "vix",
    "us_hy_oas",
    "treasury_10y",
    "usd_krw",
    "gold",
    "crude_oil",
    "us_sox_index",
    "us_nasdaq_index",
    "us_snp500_index",
    "korea_kospi_index",
    "korea_kosdaq_index",
]

MOJIBAKE_MARKERS = (
    "\u00c2",
    "\u00c3",
    "\u00e2",
    "\u20ac",
    "\u2122",
    "\ufffd",
    "\u0080",
    "\u0082",
    "\u0091",
    "\u0092",
    "\u0093",
    "\u0094",
    "\u0096",
    "\u0097",
    "\u0099",
)

COMMON_MOJIBAKE_REPLACEMENTS = (
    ("\u00e2\u0080\u0091", "-"),
    ("\u00e2\u0080\u0092", "-"),
    ("\u00e2\u0080\u0093", "-"),
    ("\u00e2\u0080\u0094", "-"),
    ("\u00e2\u0080\u0098", "'"),
    ("\u00e2\u0080\u0099", "'"),
    ("\u00e2\u0080\u009c", '"'),
    ("\u00e2\u0080\u009d", '"'),
    ("\u00e2\u0080\u00a6", "..."),
    ("\u00c2\u00a0", " "),
)

UNICODE_PUNCTUATION_TRANSLATION = str.maketrans(
    {
        "\u00a0": " ",
        "\u200b": "",
        "\u200c": "",
        "\u200d": "",
        "\ufeff": "",
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
    }
)


class AnalysisReportStore:
    """Persist per-analysis artifacts to a local UTF-8 directory."""

    def __init__(self, base_dir: Path, analysis_id: str, enabled: bool) -> None:
        self.enabled = enabled
        self.analysis_id = analysis_id
        self.base_dir = Path(base_dir)
        self.run_dir = self.base_dir / datetime.now(timezone.utc).strftime("%Y-%m-%d") / analysis_id
        self._files: dict[str, Path] = {}

    def path_for(self, filename: str) -> Path:
        """Return the target file path for an artifact."""
        return self.run_dir / filename

    def directory(self) -> str | None:
        """Return the absolute run directory path when enabled."""
        if not self.enabled:
            return None
        return str(self.run_dir.resolve())

    def file_paths(self, include: list[Path] | None = None) -> list[str]:
        """Return the absolute artifact paths."""
        if not self.enabled:
            return []
        paths = {path.resolve() for path in self._files.values()}
        if include:
            paths.update(path.resolve() for path in include)
        return sorted(str(path) for path in paths)

    def write_json(self, filename: str, payload: Any) -> Path | None:
        """Write a JSON artifact using UTF-8."""
        if not self.enabled:
            return None
        path = self.path_for(filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
            handle.write("\n")
        self._files[filename] = path
        return path

    def write_text(self, filename: str, content: str) -> Path | None:
        """Write a UTF-8 text artifact."""
        if not self.enabled:
            return None
        path = self.path_for(filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(content.rstrip())
            handle.write("\n")
        self._files[filename] = path
        return path


class LLMAnalyzerUnavailable(RuntimeError):
    """Raised when the LLM analyzer cannot be used."""


class LLMHiddenContextOrchestrator:
    """LLM-first analyzer backed by controlled MCP data collection."""

    def __init__(self, settings: Settings, bridges: list[MCPServerBridge]) -> None:
        self.settings = settings
        self.bridges = bridges
        self.bridge_index = {bridge.server_label: bridge for bridge in bridges}
        self.market_bridge = self.bridge_index.get("market_data")
        self.tavily_bridge = self.bridge_index.get("tavily")
        self.client = (
            AsyncOpenAI(
                api_key=settings.openai_api_key,
                timeout=settings.openai_request_timeout_seconds,
                max_retries=0,
            )
            if settings.openai_api_key
            else None
        )

    @property
    def available(self) -> bool:
        """Return True when the analyzer is fully configured."""
        return bool(
            self.settings.use_llm_analyzer
            and self.client is not None
            and self.market_bridge is not None
            and self.tavily_bridge is not None
        )

    async def aclose(self) -> None:
        """Close the underlying OpenAI client."""
        if self.client is not None:
            await self.client.close()

    async def analyze(self, request: AnalysisRequest) -> AnalysisResponse:
        """Collect MCP data, run compact LLM reasoning, and return a full response."""
        if not self.available:
            raise LLMAnalyzerUnavailable("LLM analyzer is disabled, unconfigured, or missing MCP bridges.")

        analysis_id = f"analysis-{uuid.uuid4().hex[:10]}"
        report_store = AnalysisReportStore(
            base_dir=self.settings.analysis_report_dir,
            analysis_id=analysis_id,
            enabled=self.settings.save_analysis_reports,
        )
        report_store.write_json("request.json", request.model_dump(mode="json"))

        try:
            collection = await self._collect_surface_context(request)
            base_signal_bundle = self._build_signal_bundle(collection, [])
            follow_up_plan, follow_up_response_id, planning_warning = await self._plan_follow_up(
                request,
                collection,
                base_signal_bundle,
                report_store=report_store,
            )
            targeted_news = await self._collect_targeted_news(request, collection, follow_up_plan.targeted_queries)
            full_signal_bundle = self._build_signal_bundle(collection, targeted_news)
            final_payload, final_response_id = await self._synthesize_analysis(
                request,
                collection,
                full_signal_bundle,
                follow_up_plan,
                targeted_news,
                report_store=report_store,
            )
            final_payload = self._trim_payload(final_payload)
            final_payload = self._stabilize_payload(final_payload, collection)
            selected_signals = self._select_signals(full_signal_bundle.signals, final_payload.important_signal_ids)

            diagnostics = {
                "analysis_engine": "llm_mcp",
                "llm_model": self.settings.openai_model,
                "llm_response_id": final_response_id,
                "llm_follow_up_response_id": follow_up_response_id,
                "llm_follow_up_queries": follow_up_plan.targeted_queries,
                "benchmark_code": collection["benchmark_code"],
                "selected_indicators": collection["selected_indicators"],
                "news_query": collection["news_query"],
                "news_summary": collection["news_summary"],
                "downstream_errors": collection["downstream_errors"],
                "tool_trace": collection["tool_trace"],
                "mcp_servers": [bridge.server_label for bridge in self.bridges],
            }
            if planning_warning:
                diagnostics["llm_planning_warning"] = planning_warning
            if report_store.directory():
                diagnostics["local_report_dir"] = report_store.directory()
                diagnostics["local_report_files"] = report_store.file_paths(
                    include=[
                        report_store.path_for("analysis_response.json"),
                        report_store.path_for("analysis_report.md"),
                    ]
                )

            response = AnalysisResponse(
                analysis_id=analysis_id,
                generated_at=utc_now(),
                input=request,
                signal_bundle=SignalBundle(signals=selected_signals),
                tensions=final_payload.tensions,
                hypotheses=final_payload.hypotheses,
                hypothesis_tests=final_payload.hypothesis_tests,
                weak_links=final_payload.weak_links,
                propagation_paths=final_payload.propagation_paths,
                final_insight=final_payload.final_insight,
                narrative=final_payload.narrative,
                report_text=final_payload.report_text,
                diagnostics=diagnostics,
            )
            report_store.write_json("analysis_response.json", response.model_dump(mode="json"))
            report_store.write_text("analysis_report.md", response.report_text)
            return response
        except Exception as exc:
            report_store.write_json(
                "failure.json",
                {
                    "analysis_id": analysis_id,
                    "generated_at": utc_now(),
                    "error": str(exc),
                },
            )
            raise

    async def _collect_surface_context(self, request: AnalysisRequest) -> dict[str, Any]:
        """Collect deterministic base evidence via MCP tools."""
        symbol = normalize_symbol(request.symbol)
        tool_trace: list[dict[str, Any]] = []

        financials, financials_error, trace = await self._safe_tool_call(
            self.market_bridge,
            "get_company_financials",
            {"symbol": symbol},
        )
        tool_trace.append(trace)

        benchmark_code = self._choose_benchmark(symbol, financials)
        selected_indicators = self._select_indicators(symbol, financials, request.indicators)
        if benchmark_code not in selected_indicators:
            selected_indicators.insert(0, benchmark_code)

        news_query = request.news_query or self._build_news_query(symbol, financials)

        stock_price_task = self._safe_tool_call(self.market_bridge, "get_stock_price", {"symbol": symbol})
        stock_timeseries_task = self._safe_tool_call(
            self.market_bridge,
            "get_stock_timeseries",
            {"symbol": symbol, "period": request.stock_period or self.settings.default_stock_period},
        )
        indicators_task = self._safe_tool_call(
            self.market_bridge,
            "get_market_indicators",
            {"indicators": selected_indicators},
        )
        news_task = self._safe_tool_call(
            self.tavily_bridge,
            "search",
            {
                "query": news_query,
                "search_depth": "basic",
                "max_results": min(request.max_news_results, 5),
                "topic": "news",
                "days": request.news_days,
            },
        )

        stock_price_result, stock_timeseries_result, indicators_result, news_result = await asyncio.gather(
            stock_price_task,
            stock_timeseries_task,
            indicators_task,
            news_task,
        )

        stock_price, stock_price_error, stock_price_trace = stock_price_result
        stock_timeseries, stock_timeseries_error, stock_timeseries_trace = stock_timeseries_result
        indicators, indicators_error, indicators_trace = indicators_result
        news, news_error, news_trace = news_result
        tool_trace.extend([stock_price_trace, stock_timeseries_trace, indicators_trace, news_trace])

        return {
            "symbol": symbol,
            "company_name": financials.get("company_name") or symbol,
            "company_financials": financials,
            "stock_price": stock_price,
            "stock_timeseries": stock_timeseries,
            "indicators": indicators,
            "exploratory_news": news,
            "benchmark_code": benchmark_code,
            "selected_indicators": selected_indicators,
            "news_query": news_query,
            "news_summary": summarize_news(news if isinstance(news, dict) else {}),
            "downstream_errors": {
                "stock_price": stock_price_error,
                "stock_timeseries": stock_timeseries_error,
                "company_financials": financials_error,
                "indicators": indicators_error,
                "news": news_error,
            },
            "tool_trace": tool_trace,
        }

    async def _plan_follow_up(
        self,
        request: AnalysisRequest,
        collection: dict[str, Any],
        signal_bundle: SignalBundle,
        report_store: AnalysisReportStore | None = None,
    ) -> tuple[LLMFollowUpPlan, str | None, str | None]:
        """Ask the model for 1-2 targeted validation queries."""
        default_query = self._default_targeted_query(collection)
        planning_context = {
            "symbol": collection["symbol"],
            "company_name": collection["company_name"],
            "benchmark_code": collection["benchmark_code"],
            "selected_indicators": collection["selected_indicators"],
            "exploratory_query": collection["news_query"],
            "news_summary": collection["news_summary"],
            "signals": [
                {"signal_id": signal.signal_id, "observed_fact": signal.observed_fact}
                for signal in signal_bundle.signals
            ],
            "exploratory_news": self._compact_news_items(collection["exploratory_news"], limit=3),
        }
        planning_input = (
            f"Target stock: {collection['symbol']}\n"
            f"Request window: stock={request.stock_period}, indicators={request.indicator_period}, news_days={request.news_days}\n"
            f"Evidence JSON:\n{json.dumps(planning_context, ensure_ascii=False, default=str)}"
        )
        if report_store is not None:
            report_store.write_json(
                "follow_up_request.json",
                {
                    "model": self.settings.openai_model,
                    "instructions": FOLLOW_UP_SYSTEM_PROMPT,
                    "input": planning_input,
                    "text_format": "LLMFollowUpPlan",
                    "metadata": {"feature": "hidden_context_follow_up_plan", "symbol": request.symbol},
                },
            )

        try:
            response = await self.client.responses.parse(
                model=self.settings.openai_model,
                instructions=FOLLOW_UP_SYSTEM_PROMPT,
                input=planning_input,
                text_format=LLMFollowUpPlan,
                max_output_tokens=500,
                reasoning={"effort": "low"},
                timeout=min(self.settings.openai_request_timeout_seconds, 45.0),
                metadata={"feature": "hidden_context_follow_up_plan", "symbol": request.symbol},
            )
            if report_store is not None:
                report_store.write_json("follow_up_response_raw.json", self._jsonable(response))
            parsed = getattr(response, "output_parsed", None)
            if parsed is None:
                raise RuntimeError("LLM follow-up planner returned no structured payload.")

            normalized_plan = self._normalize_follow_up_plan(parsed)
            queries = self._dedupe_strings(normalized_plan.targeted_queries)[:2] or [default_query]
            plan = LLMFollowUpPlan(
                leading_hypotheses=self._dedupe_strings(normalized_plan.leading_hypotheses)[:2],
                targeted_queries=queries,
            )
            if report_store is not None:
                report_store.write_json(
                    "follow_up_plan.json",
                    {
                        "response_id": response.id,
                        "warning": None,
                        "plan": plan.model_dump(mode="json"),
                    },
                )
            return (
                plan,
                response.id,
                None,
            )
        except Exception as exc:
            fallback_plan = LLMFollowUpPlan(leading_hypotheses=[], targeted_queries=[default_query])
            if report_store is not None:
                report_store.write_json(
                    "follow_up_plan.json",
                    {
                        "response_id": None,
                        "warning": str(exc),
                        "plan": fallback_plan.model_dump(mode="json"),
                    },
                )
            return (
                fallback_plan,
                None,
                str(exc),
            )

    async def _collect_targeted_news(
        self,
        request: AnalysisRequest,
        collection: dict[str, Any],
        queries: list[str],
    ) -> list[dict[str, Any]]:
        """Fetch follow-up Tavily results for LLM-planned validation queries."""
        targeted_news: list[dict[str, Any]] = []
        for query in self._dedupe_strings(queries)[:2]:
            payload, error, trace = await self._safe_tool_call(
                self.tavily_bridge,
                "search",
                {
                    "query": query,
                    "search_depth": "basic",
                    "max_results": min(request.max_news_results, 3),
                    "topic": "news",
                    "days": request.news_days,
                },
            )
            collection["tool_trace"].append(trace)
            targeted_news.append({"query": query, "payload": payload, "error": error})
        return targeted_news

    async def _synthesize_analysis(
        self,
        request: AnalysisRequest,
        collection: dict[str, Any],
        signal_bundle: SignalBundle,
        follow_up_plan: LLMFollowUpPlan,
        targeted_news: list[dict[str, Any]],
        report_store: AnalysisReportStore | None = None,
    ) -> tuple[LLMAnalysisPayload, str]:
        """Run the final compact reasoning step."""
        context = {
            "symbol": collection["symbol"],
            "company_name": collection["company_name"],
            "benchmark_code": collection["benchmark_code"],
            "selected_indicators": collection["selected_indicators"],
            "request": {
                "stock_period": request.stock_period,
                "indicator_period": request.indicator_period,
                "news_days": request.news_days,
                "max_news_results": request.max_news_results,
            },
            "company_financials": self._compact_financials(collection["company_financials"]),
            "stock_price": self._compact_stock_price(collection["stock_price"]),
            "stock_timeseries": self._compact_stock_timeseries(collection["stock_timeseries"]),
            "indicator_snapshots": self._compact_indicator_payload(
                collection["indicators"],
                collection["selected_indicators"],
            ),
            "news_summary": collection["news_summary"],
            "follow_up_plan": follow_up_plan.model_dump(mode="json"),
            "signals": [
                {
                    "signal_id": signal.signal_id,
                    "observed_fact": signal.observed_fact,
                    "source_ref": signal.source_ref,
                }
                for signal in signal_bundle.signals
            ],
            "exploratory_news": self._compact_news_items(collection["exploratory_news"], limit=3),
            "targeted_news": [
                {
                    "query": item["query"],
                    "error": item["error"],
                    "articles": self._compact_news_items(item["payload"], limit=3),
                }
                for item in targeted_news
            ],
        }
        analysis_input = (
            f"Analyze {collection['symbol']} as a hidden-context discovery task.\n"
            f"Use the compact evidence JSON below and reference only the supplied `signal_id` values.\n"
            f"Evidence JSON:\n{json.dumps(context, ensure_ascii=False, default=str)}"
        )
        if report_store is not None:
            report_store.write_json(
                "final_analysis_request.json",
                {
                    "model": self.settings.openai_model,
                    "instructions": ANALYSIS_SYSTEM_PROMPT,
                    "input": analysis_input,
                    "text_format": "LLMAnalysisPayload",
                    "metadata": {"feature": "hidden_context_compact_llm", "symbol": request.symbol},
                },
            )

        response = await self.client.responses.parse(
            model=self.settings.openai_model,
            instructions=ANALYSIS_SYSTEM_PROMPT,
            input=analysis_input,
            text_format=LLMAnalysisPayload,
            max_output_tokens=self.settings.openai_max_output_tokens,
            reasoning={"effort": self.settings.openai_reasoning_effort},
            timeout=self.settings.openai_request_timeout_seconds,
            metadata={"feature": "hidden_context_compact_llm", "symbol": request.symbol},
        )
        if report_store is not None:
            report_store.write_json("final_llm_response_raw.json", self._jsonable(response))
        parsed = getattr(response, "output_parsed", None)
        if parsed is None:
            raise RuntimeError("LLM response did not produce a structured analysis payload.")
        normalized_payload = self._normalize_analysis_payload(parsed)
        if report_store is not None:
            report_store.write_json(
                "final_analysis_payload.json",
                normalized_payload.model_dump(mode="json"),
            )
            report_store.write_text("final_analysis_report.md", normalized_payload.report_text)
        return normalized_payload, response.id

    async def _safe_tool_call(
        self,
        bridge: MCPServerBridge | None,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
        """Execute a bridge tool call and capture trace metadata."""
        full_tool_name = tool_name
        if bridge is None:
            error = "required MCP bridge is unavailable"
            payload = {"error": error}
            return payload, error, self._trace_entry(full_tool_name, arguments, payload, ok=False)

        prefixed_name = bridge.prefixed_tool_name(tool_name)
        try:
            payload = await bridge.call_prefixed_tool(prefixed_name, arguments)
            if not isinstance(payload, dict):
                payload = {"data": payload}
            error = payload.get("error")
            return payload, error, self._trace_entry(prefixed_name, arguments, payload, ok=error is None)
        except Exception as exc:
            error = str(exc)
            payload = {"error": error}
            return payload, error, self._trace_entry(prefixed_name, arguments, payload, ok=False)

    def _trace_entry(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        payload: dict[str, Any],
        ok: bool,
    ) -> dict[str, Any]:
        """Create a compact diagnostics entry for a tool call."""
        return {
            "tool_name": tool_name,
            "arguments": arguments,
            "ok": ok,
            "result_preview": self._preview(payload),
        }

    def _build_signal_bundle(
        self,
        collection: dict[str, Any],
        targeted_news: list[dict[str, Any]],
    ) -> SignalBundle:
        """Construct a compact signal bundle from MCP data."""
        symbol = collection["symbol"]
        company_name = collection["company_name"]
        signals: list[Signal] = []

        stock_price = collection["stock_price"]
        stock_timeseries = collection["stock_timeseries"]
        financials = collection["company_financials"]
        indicators = collection["indicators"]

        if not stock_price.get("error") and stock_price.get("price") is not None:
            signals.append(
                Signal(
                    signal_id="stock_price",
                    source_type="market_data",
                    source_ref=symbol,
                    timestamp=stock_price.get("timestamp", utc_now()),
                    entities=[symbol, company_name],
                    observed_fact=(
                        f"{symbol} last price is {stock_price.get('price')} {stock_price.get('currency', 'USD')}, "
                        f"with 1d move {self._format_pct(stock_price.get('change_percent'))}."
                    ),
                    confidence=0.95,
                    notes="Source: market_data_server.get_stock_price",
                )
            )

        stock_snapshot = stock_timeseries.get("snapshot") or {}
        if stock_snapshot and not stock_timeseries.get("error"):
            signals.append(
                Signal(
                    signal_id="stock_timeseries",
                    source_type="market_data",
                    source_ref=symbol,
                    timestamp=stock_timeseries.get("timestamp", utc_now()),
                    entities=[symbol, company_name],
                    observed_fact=(
                        f"{symbol} return_5d is {self._format_pct(stock_snapshot.get('return_5d'))}, "
                        f"return_20d is {self._format_pct(stock_snapshot.get('return_20d'))}, and volume is "
                        f"{self._format_ratio(stock_snapshot.get('volume_ratio_20d'))} of its 20d average."
                    ),
                    confidence=0.95,
                    notes="Source: market_data_server.get_stock_timeseries",
                )
            )

        if not financials.get("error"):
            signals.append(
                Signal(
                    signal_id="company_financials",
                    source_type="market_data",
                    source_ref=symbol,
                    timestamp=financials.get("last_updated", utc_now()),
                    entities=[symbol, company_name],
                    observed_fact=(
                        f"{company_name} is in {financials.get('sector', 'unknown sector')} / "
                        f"{financials.get('industry', 'unknown industry')} with market cap "
                        f"{financials.get('market_cap', 'N/A')} and trailing PE {financials.get('pe_ratio')}."
                    ),
                    confidence=0.9,
                    notes="Source: market_data_server.get_company_financials",
                )
            )

        indicator_payload = indicators.get("data") or {}
        for code in self._prioritize_indicator_codes(
            collection["selected_indicators"],
            collection["benchmark_code"],
        )[:4]:
            snapshot = indicator_payload.get(code) or {}
            if not snapshot or snapshot.get("error") or snapshot.get("value") is None:
                continue
            signals.append(
                Signal(
                    signal_id=f"indicator_{code}",
                    source_type="market_data",
                    source_ref=code,
                    timestamp=snapshot.get("as_of", utc_now()),
                    entities=[symbol, code],
                    observed_fact=self._indicator_observed_fact(code, snapshot),
                    confidence=0.9,
                    notes="Source: market_data_server.get_market_indicators",
                )
            )

        seen_urls: set[str] = set()
        for index, article in enumerate(
            self._compact_news_items(collection["exploratory_news"], limit=2),
            start=1,
        ):
            if article["url"] in seen_urls:
                continue
            seen_urls.add(article["url"])
            signals.append(
                self._news_signal(
                    "news_exploratory",
                    index,
                    symbol,
                    company_name,
                    article,
                    collection["news_query"],
                )
            )

        targeted_index = 1
        for item in targeted_news:
            for article in self._compact_news_items(item["payload"], limit=2):
                if article["url"] in seen_urls:
                    continue
                seen_urls.add(article["url"])
                signals.append(
                    self._news_signal(
                        "news_targeted",
                        targeted_index,
                        symbol,
                        company_name,
                        article,
                        item["query"],
                    )
                )
                targeted_index += 1
                if targeted_index > 2:
                    break
            if targeted_index > 2:
                break

        return SignalBundle(signals=signals)

    def _news_signal(
        self,
        prefix: str,
        index: int,
        symbol: str,
        company_name: str,
        article: dict[str, Any],
        query: str,
    ) -> Signal:
        """Create a compact signal from a news article."""
        return Signal(
            signal_id=f"{prefix}_{index}",
            source_type="news",
            source_ref=article["url"],
            timestamp=article["published_date"] or utc_now(),
            entities=[symbol, company_name],
            observed_fact=f"{article['title']}: {article['snippet']}",
            confidence=self._clamp_confidence(article.get("score")),
            notes=f"Source: tavily_server.search | query={query}",
        )

    def _select_signals(self, signals: list[Signal], preferred_ids: list[str]) -> list[Signal]:
        """Honor LLM-selected signal ids while keeping the bundle compact."""
        by_id = {signal.signal_id: signal for signal in signals}
        selected: list[Signal] = []
        seen: set[str] = set()

        for signal_id in preferred_ids:
            signal = by_id.get(signal_id)
            if signal and signal.signal_id not in seen:
                selected.append(signal)
                seen.add(signal.signal_id)
            if len(selected) >= 8:
                return selected

        for signal in signals:
            if signal.signal_id in seen:
                continue
            selected.append(signal)
            seen.add(signal.signal_id)
            if len(selected) >= 8:
                break
        return selected

    def _trim_payload(self, payload: LLMAnalysisPayload) -> LLMAnalysisPayload:
        """Apply conservative post-parse clipping for compact final responses."""
        final_insight = payload.final_insight.model_copy(
            update={
                "trigger_conditions": payload.final_insight.trigger_conditions[:3],
                "propagation_path": payload.final_insight.propagation_path[:3],
                "monitor_next": payload.final_insight.monitor_next[:5],
                "invalidators": payload.final_insight.invalidators[:3],
            }
        )
        return payload.model_copy(
            update={
                "important_signal_ids": payload.important_signal_ids[:8],
                "tensions": payload.tensions[:2],
                "hypotheses": payload.hypotheses[:2],
                "hypothesis_tests": payload.hypothesis_tests[:2],
                "weak_links": payload.weak_links[:2],
                "propagation_paths": payload.propagation_paths[:2],
                "final_insight": final_insight,
            }
        )

    def _stabilize_payload(
        self,
        payload: LLMAnalysisPayload,
        collection: dict[str, Any],
    ) -> LLMAnalysisPayload:
        """Enforce minimum list sizes for user-facing fields."""
        defaults = [
            f"{collection['symbol']} earnings/guidance",
            collection["benchmark_code"],
            "vix" if "vix" in collection["selected_indicators"] else "us_hy_oas",
        ]
        final_insight = payload.final_insight.model_copy(
            update={
                "monitor_next": self._merge_with_defaults(
                    payload.final_insight.monitor_next,
                    defaults,
                    minimum=3,
                    limit=5,
                ),
                "trigger_conditions": self._merge_with_defaults(
                    payload.final_insight.trigger_conditions,
                    [collection["benchmark_code"], "vix", "us_hy_oas"],
                    minimum=2,
                    limit=3,
                ),
                "invalidators": self._merge_with_defaults(
                    payload.final_insight.invalidators,
                    [f"{collection['symbol']} re-accelerates versus {collection['benchmark_code']}"],
                    minimum=1,
                    limit=3,
                ),
            }
        )
        return payload.model_copy(update={"final_insight": final_insight})

    def _choose_benchmark(self, symbol: str, financials: dict[str, Any]) -> str:
        """Choose a benchmark using the same heuristics as the deterministic pipeline."""
        if is_korean_symbol(symbol):
            return "korea_kospi_index"

        industry = str(financials.get("industry") or "").lower()
        sector = str(financials.get("sector") or "").lower()
        if "semiconductor" in industry or "semiconductor" in sector:
            return "us_sox_index"
        if "technology" in sector:
            return "us_nasdaq_index"
        return "us_snp500_index"

    def _select_indicators(
        self,
        symbol: str,
        financials: dict[str, Any],
        requested: list[str] | None,
    ) -> list[str]:
        """Pick a focused indicator set for the symbol."""
        if requested:
            return list(dict.fromkeys(requested))

        common = ["vix", "treasury_10y", "gold", "crude_oil", "usd_krw", "us_hy_oas"]
        if is_korean_symbol(symbol):
            regional = [
                "korea_kospi_index",
                "korea_kosdaq_index",
                "kr_base_rate",
                "kr_ktb_10y",
                "kr_usdkrw",
                "kr_exports",
                "kr_cpi_headline",
            ]
        else:
            regional = [
                "us_snp500_index",
                "us_nasdaq_index",
                "us_sox_index",
                "us_policy_rate",
                "us_ism_pmi",
                "us_10y_breakeven",
            ]

        sector = str(financials.get("sector") or "").lower()
        industry = str(financials.get("industry") or "").lower()
        if "energy" in sector:
            regional.append("us_energy_sector_etf")
        if "financial" in sector:
            regional.append("us_financial_sector_etf")
        if "semiconductor" in industry or "semiconductor" in sector:
            regional.append("us_semiconductor_etf_soxx")

        return list(dict.fromkeys(common + regional))

    def _build_news_query(self, symbol: str, financials: dict[str, Any]) -> str:
        """Create the broad exploratory news query."""
        company_name = financials.get("company_name")
        if company_name:
            return f"{company_name} stock earnings outlook guidance latest news"
        return f"{symbol} stock earnings outlook guidance latest news"

    def _default_targeted_query(self, collection: dict[str, Any]) -> str:
        """Fallback targeted query when the planner cannot run."""
        company_name = collection["company_name"]
        benchmark = collection["benchmark_code"]
        return f"{company_name} earnings guidance demand regulation analyst vs {benchmark}"

    def _prioritize_indicator_codes(self, selected: list[str], benchmark_code: str) -> list[str]:
        """Return signal-priority order for indicator snapshots."""
        ordered: list[str] = [benchmark_code]
        for code in INDICATOR_PRIORITY:
            if code in selected and code not in ordered:
                ordered.append(code)
        for code in selected:
            if code not in ordered:
                ordered.append(code)
        return ordered

    def _compact_financials(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Compact company fundamentals for LLM input."""
        if payload.get("error"):
            return {"error": payload["error"]}
        return {
            "company_name": payload.get("company_name"),
            "sector": payload.get("sector"),
            "industry": payload.get("industry"),
            "market_cap": payload.get("market_cap"),
            "pe_ratio": payload.get("pe_ratio"),
            "forward_pe": payload.get("forward_pe"),
            "revenue": payload.get("revenue"),
            "profit_margin": payload.get("profit_margin"),
        }

    def _compact_stock_price(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Compact stock price output for LLM input."""
        if payload.get("error"):
            return {"error": payload["error"]}
        return {
            "symbol": payload.get("symbol"),
            "price": payload.get("price"),
            "change_percent": payload.get("change_percent"),
            "currency": payload.get("currency"),
            "timestamp": payload.get("timestamp"),
        }

    def _compact_stock_timeseries(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Compact stock timeseries output for LLM input."""
        if payload.get("error"):
            return {"error": payload["error"]}
        snapshot = payload.get("snapshot") or {}
        return {
            "symbol": payload.get("symbol"),
            "period": payload.get("period"),
            "snapshot": {
                "latest_close": snapshot.get("latest_close"),
                "change_percent": snapshot.get("change_percent"),
                "return_5d": snapshot.get("return_5d"),
                "return_20d": snapshot.get("return_20d"),
                "return_60d": snapshot.get("return_60d"),
                "volume_ratio_20d": snapshot.get("volume_ratio_20d"),
                "as_of": snapshot.get("as_of"),
            },
        }

    def _compact_indicator_payload(
        self,
        payload: dict[str, Any],
        selected_codes: list[str],
    ) -> dict[str, Any]:
        """Compact indicator snapshots for LLM input."""
        if payload.get("error"):
            return {"error": payload["error"]}
        data = payload.get("data") or {}
        compact: dict[str, Any] = {}
        for code in selected_codes[:12]:
            snapshot = data.get(code) or {}
            if not snapshot or snapshot.get("error"):
                continue
            compact[code] = {
                "value": snapshot.get("value"),
                "change_pct": snapshot.get("change_pct"),
                "window_change_pct": snapshot.get("window_change_pct"),
                "position_in_window_pct": snapshot.get("position_in_window_pct"),
                "as_of": snapshot.get("as_of"),
                "source": snapshot.get("source"),
                "frequency": snapshot.get("frequency"),
                "description": snapshot.get("description"),
                "unit_hint": snapshot.get("unit_hint"),
            }
        return compact

    def _compact_news_items(self, payload: dict[str, Any], limit: int) -> list[dict[str, Any]]:
        """Reduce Tavily output to a small set of article cards."""
        results = (payload or {}).get("results") or []
        compact_items: list[dict[str, Any]] = []
        for article in results[:limit]:
            compact_items.append(
                {
                    "title": self._clean_text(article.get("title"), 120),
                    "url": article.get("url") or "",
                    "published_date": article.get("published_date") or article.get("published_at") or "",
                    "score": article.get("score"),
                    "snippet": self._clean_text(article.get("content"), 220),
                }
            )
        return compact_items

    def _indicator_observed_fact(self, code: str, snapshot: dict[str, Any]) -> str:
        """Render an indicator snapshot into a short factual sentence."""
        bits = [
            f"{code} value is {snapshot.get('value')}",
            f"daily change {self._format_pct(snapshot.get('change_pct'))}",
            f"window change {self._format_pct(snapshot.get('window_change_pct'))}",
            f"as of {snapshot.get('as_of')}",
        ]
        if snapshot.get("description"):
            bits.insert(0, str(snapshot["description"]))
        return ", ".join(bits[:4]) + "."

    def _format_pct(self, value: Any) -> str:
        """Format a percentage-like value."""
        try:
            return f"{float(value):.2f}%"
        except (TypeError, ValueError):
            return "n/a"

    def _format_ratio(self, value: Any) -> str:
        """Format a multiplicative ratio."""
        try:
            return f"{float(value):.2f}x"
        except (TypeError, ValueError):
            return "n/a"

    def _clean_text(self, value: Any, limit: int) -> str:
        """Normalize whitespace and trim to a bounded length."""
        text = self._normalize_text(value)
        if len(text) <= limit:
            return text
        return text[: limit - 3].rstrip() + "..."

    def _clamp_confidence(self, value: Any) -> float:
        """Convert Tavily scores into a bounded confidence value."""
        try:
            score = float(value)
        except (TypeError, ValueError):
            return 0.3
        return max(0.1, min(score, 0.95))

    def _dedupe_strings(self, values: list[str]) -> list[str]:
        """Return de-duplicated, non-empty strings preserving order."""
        deduped: list[str] = []
        seen: set[str] = set()
        for value in values:
            cleaned = self._normalize_text(value)
            if not cleaned:
                continue
            key = cleaned.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(cleaned)
        return deduped

    def _merge_with_defaults(
        self,
        values: list[str],
        defaults: list[str],
        minimum: int,
        limit: int,
    ) -> list[str]:
        """Ensure a user-facing string list has sensible fallback items."""
        merged = self._dedupe_strings([*values, *defaults])
        if len(merged) < minimum:
            return merged[:limit]
        return merged[:limit]

    def _jsonable(self, value: Any) -> Any:
        """Convert SDK objects into JSON-friendly structures."""
        if hasattr(value, "model_dump"):
            return value.model_dump(mode="json")
        if hasattr(value, "to_dict"):
            return value.to_dict()
        return value

    def _normalize_text(self, value: Any) -> str:
        """Repair common mojibake patterns and collapse whitespace."""
        text = str(value or "")
        for source, target in COMMON_MOJIBAKE_REPLACEMENTS:
            text = text.replace(source, target)
        text = self._repair_mojibake(text)
        text = unicodedata.normalize("NFKC", text)
        text = text.translate(UNICODE_PUNCTUATION_TRANSLATION)
        text = " ".join(text.split())
        return text.strip()

    def _normalize_report_text(self, value: Any) -> str:
        """Repair mojibake while preserving readable paragraph breaks."""
        lines: list[str] = []
        for raw_line in str(value or "").splitlines():
            normalized_line = self._normalize_text(raw_line)
            if normalized_line or (lines and lines[-1]):
                lines.append(normalized_line)
        return "\n".join(lines).strip()

    def _repair_mojibake(self, text: str) -> str:
        """Attempt a conservative UTF-8 repair for common mis-decoded text."""
        if self._mojibake_score(text) == 0:
            return text

        best = text
        best_score = self._mojibake_score(text)
        for codec in ("cp1252", "latin-1"):
            try:
                candidate = text.encode(codec).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            candidate_score = self._mojibake_score(candidate)
            if candidate_score < best_score:
                best = candidate
                best_score = candidate_score
        return best

    def _mojibake_score(self, text: str) -> int:
        """Count suspicious mojibake markers to compare candidate repairs."""
        return sum(text.count(marker) for marker in MOJIBAKE_MARKERS)

    def _normalize_follow_up_plan(self, plan: LLMFollowUpPlan) -> LLMFollowUpPlan:
        """Normalize free-text follow-up fields."""
        return plan.model_copy(
            update={
                "leading_hypotheses": self._dedupe_strings(plan.leading_hypotheses),
                "targeted_queries": self._dedupe_strings(plan.targeted_queries),
            }
        )

    def _normalize_analysis_payload(self, payload: LLMAnalysisPayload) -> LLMAnalysisPayload:
        """Normalize free-text fields returned by the LLM."""
        final_insight = payload.final_insight.model_copy(
            update={
                "surface_summary": self._normalize_text(payload.final_insight.surface_summary),
                "hidden_context": self._normalize_text(payload.final_insight.hidden_context),
                "best_explanation": self._normalize_text(payload.final_insight.best_explanation),
                "weakest_point": self._normalize_text(payload.final_insight.weakest_point),
                "trigger_conditions": self._dedupe_strings(payload.final_insight.trigger_conditions),
                "propagation_path": self._dedupe_strings(payload.final_insight.propagation_path),
                "monitor_next": self._dedupe_strings(payload.final_insight.monitor_next),
                "invalidators": self._dedupe_strings(payload.final_insight.invalidators),
            }
        )
        return payload.model_copy(
            update={
                "important_signal_ids": self._dedupe_strings(payload.important_signal_ids),
                "tensions": [
                    item.model_copy(
                        update={
                            "signals_involved": self._dedupe_strings(item.signals_involved),
                            "description": self._normalize_text(item.description),
                            "interesting_because": self._normalize_text(item.interesting_because),
                        }
                    )
                    for item in payload.tensions
                ],
                "hypotheses": [
                    item.model_copy(
                        update={
                            "statement": self._normalize_text(item.statement),
                            "explains": self._dedupe_strings(item.explains),
                            "supporting_logic": self._normalize_text(item.supporting_logic),
                            "support_needed": self._dedupe_strings(item.support_needed),
                            "refutation_signals": self._dedupe_strings(item.refutation_signals),
                            "hypothesis_family": self._normalize_text(item.hypothesis_family),
                        }
                    )
                    for item in payload.hypotheses
                ],
                "hypothesis_tests": [
                    item.model_copy(
                        update={
                            "targeted_queries": self._dedupe_strings(item.targeted_queries),
                            "supporting_evidence": self._dedupe_strings(item.supporting_evidence),
                            "refuting_evidence": self._dedupe_strings(item.refuting_evidence),
                            "unresolved_gaps": self._dedupe_strings(item.unresolved_gaps),
                        }
                    )
                    for item in payload.hypothesis_tests
                ],
                "weak_links": [
                    item.model_copy(
                        update={
                            "description": self._normalize_text(item.description),
                            "why_fragile": self._normalize_text(item.why_fragile),
                            "threshold_candidates": self._dedupe_strings(item.threshold_candidates),
                            "impact_if_triggered": self._normalize_text(item.impact_if_triggered),
                        }
                    )
                    for item in payload.weak_links
                ],
                "propagation_paths": [
                    item.model_copy(
                        update={
                            "trigger": self._normalize_text(item.trigger),
                            "first_order_effect": self._normalize_text(item.first_order_effect),
                            "second_order_effect": self._normalize_text(item.second_order_effect),
                            "downstream_targets": self._dedupe_strings(item.downstream_targets),
                        }
                    )
                    for item in payload.propagation_paths
                ],
                "final_insight": final_insight,
                "narrative": self._normalize_text(payload.narrative),
                "report_text": self._normalize_report_text(payload.report_text),
            }
        )

    def _preview(self, payload: Any) -> str:
        """Create a compact diagnostics preview."""
        dumped = json.dumps(payload, ensure_ascii=False, default=str)
        return dumped[:500]
