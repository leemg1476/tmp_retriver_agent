"""Stage-based hidden-context discovery pipeline."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any

from src.context_agent.clients import MarketDataClient, TavilySearchClient
from src.context_agent.config import Settings
from src.context_agent.models import (
    AnalysisRequest,
    AnalysisResponse,
    FinalInsight,
    Hypothesis,
    HypothesisTest,
    PropagationPath,
    Signal,
    SignalBundle,
    Tension,
    WeakLink,
)


POSITIVE_NEWS_KEYWORDS = {
    "beat",
    "beats",
    "upgrade",
    "upgraded",
    "raises guidance",
    "strong demand",
    "record",
    "partnership",
    "contract",
    "approval",
    "order growth",
    "buyback",
    "launch",
    "gain",
    "surge",
    "rally",
    "growth",
}

NEGATIVE_NEWS_KEYWORDS = {
    "miss",
    "misses",
    "guidance cut",
    "cut guidance",
    "downgrade",
    "downgraded",
    "lawsuit",
    "probe",
    "investigation",
    "delay",
    "recall",
    "weak demand",
    "margin pressure",
    "decline",
    "slump",
    "selloff",
    "risk",
    "concern",
    "tariff",
}


def utc_now() -> str:
    """Return an ISO8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def safe_float(value: Any) -> float | None:
    """Convert arbitrary numeric values into floats when possible."""
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_symbol(symbol: str) -> str:
    """Normalize local stock codes into yfinance-compatible symbols."""
    cleaned = symbol.strip().upper()
    if cleaned.isdigit() and len(cleaned) == 6:
        return f"{cleaned}.KS"
    return cleaned


def is_korean_symbol(symbol: str) -> bool:
    """Return True for Korean equity symbol conventions."""
    normalized = normalize_symbol(symbol)
    return normalized.endswith(".KS") or normalized.endswith(".KQ")


def extract_series(bundle: dict[str, Any], indicator_code: str) -> dict[str, float]:
    """Extract a raw indicator series from the grouped timeseries payload."""
    timeseries = (bundle or {}).get("timeseries") or {}
    for group_key in ("daily", "monthly", "quarterly", "quaterly"):
        group = timeseries.get(group_key) or {}
        if indicator_code in group:
            return {
                date_key: value
                for date_key, value in group[indicator_code].items()
                if safe_float(value) is not None
            }
    return {}


def ordered_points(series: dict[str, float]) -> list[tuple[str, float]]:
    """Return chronologically sorted date/value points."""
    return sorted(
        ((date_key, safe_float(value)) for date_key, value in series.items()),
        key=lambda item: item[0],
    )


def latest_point(series: dict[str, float]) -> tuple[str | None, float | None]:
    """Return latest point from a date-keyed series."""
    points = [(date_key, value) for date_key, value in ordered_points(series) if value is not None]
    if not points:
        return None, None
    return points[-1]


def return_over_lookback(series: dict[str, float], lookback: int) -> float | None:
    """Return percentage change over a given observation lookback."""
    points = [(date_key, value) for date_key, value in ordered_points(series) if value is not None]
    if len(points) <= lookback:
        return None
    latest_value = points[-1][1]
    prior_value = points[-(lookback + 1)][1]
    if prior_value in (None, 0):
        return None
    return ((latest_value - prior_value) / prior_value) * 100


def delta_from_previous(series: dict[str, float]) -> float | None:
    """Return absolute change versus the previous observation."""
    points = [(date_key, value) for date_key, value in ordered_points(series) if value is not None]
    if len(points) < 2:
        return None
    return points[-1][1] - points[-2][1]


def pct_change_from_previous(series: dict[str, float]) -> float | None:
    """Return percentage change from the immediately previous observation."""
    points = [(date_key, value) for date_key, value in ordered_points(series) if value is not None]
    if len(points) < 2 or points[-2][1] == 0:
        return None
    return ((points[-1][1] - points[-2][1]) / points[-2][1]) * 100


def keyword_sentiment_score(text: str) -> int:
    """Simple keyword-based news scoring."""
    lowered = text.lower()
    positive_hits = sum(1 for keyword in POSITIVE_NEWS_KEYWORDS if keyword in lowered)
    negative_hits = sum(1 for keyword in NEGATIVE_NEWS_KEYWORDS if keyword in lowered)
    return positive_hits - negative_hits


def summarize_news(news_payload: dict[str, Any]) -> dict[str, Any]:
    """Summarize article flow into a compact sentiment view."""
    articles = news_payload.get("results") or []
    scores: list[int] = []
    positive = 0
    negative = 0
    matched_keywords: dict[str, int] = {}

    for article in articles:
        text = f"{article.get('title', '')} {article.get('content', '')}"
        lowered = text.lower()
        score = keyword_sentiment_score(text)
        scores.append(score)
        if score > 0:
            positive += 1
        elif score < 0:
            negative += 1

        for keyword in POSITIVE_NEWS_KEYWORDS | NEGATIVE_NEWS_KEYWORDS:
            if keyword in lowered:
                matched_keywords[keyword] = matched_keywords.get(keyword, 0) + 1

    total_score = sum(scores)
    if total_score >= 2 and positive > negative:
        bias = "positive"
    elif total_score <= -2 and negative > positive:
        bias = "negative"
    elif articles:
        bias = "mixed"
    else:
        bias = "neutral"

    top_keywords = sorted(matched_keywords.items(), key=lambda item: item[1], reverse=True)[:5]
    return {
        "count": len(articles),
        "bias": bias,
        "positive_articles": positive,
        "negative_articles": negative,
        "score": total_score,
        "top_keywords": [keyword for keyword, _count in top_keywords],
    }


def compact_article(article: dict[str, Any]) -> str:
    """Create a short article label for evidence outputs."""
    title = article.get("title", "Untitled")
    published = article.get("published_date") or article.get("published_at") or "undated"
    return f"{title} [{published}]"


class SignalCollector:
    """Stage 1. Collect heterogeneous surface signals."""

    def __init__(
        self,
        market_client: MarketDataClient,
        tavily_client: TavilySearchClient,
        settings: Settings,
    ) -> None:
        self.market_client = market_client
        self.tavily_client = tavily_client
        self.settings = settings

    async def collect(self, request: AnalysisRequest) -> tuple[dict[str, Any], SignalBundle]:
        """Collect stock, indicator, and news signals."""
        normalized_symbol = normalize_symbol(request.symbol)
        financials = await self._safe_await(self.market_client.get_company_financials(normalized_symbol))
        selected_indicators = self._select_indicators(normalized_symbol, financials, request.indicators)
        benchmark_code = self._choose_benchmark(normalized_symbol, financials)
        if benchmark_code not in selected_indicators:
            selected_indicators.insert(0, benchmark_code)

        news_query = request.news_query or self._build_news_query(normalized_symbol, financials)

        stock_price_task = self._safe_await(self.market_client.get_stock_price(normalized_symbol))
        stock_series_task = self._safe_await(
            self.market_client.get_stock_timeseries(
                normalized_symbol,
                period=request.stock_period or self.settings.default_stock_period,
            )
        )
        indicator_task = self._safe_await(
            self.market_client.get_indicator_timeseries(
                selected_indicators,
                period=request.indicator_period or self.settings.default_indicator_period,
            )
        )
        news_task = self._safe_await(
            self.tavily_client.search_news(
                query=news_query,
                max_results=request.max_news_results,
                days=request.news_days,
                topic="news",
                search_depth="advanced",
            )
        )

        stock_price, stock_timeseries, indicators, news = await asyncio.gather(
            stock_price_task,
            stock_series_task,
            indicator_task,
            news_task,
        )

        raw_bundle = {
            "symbol": normalized_symbol,
            "company_name": financials.get("company_name") or normalized_symbol,
            "benchmark_code": benchmark_code,
            "selected_indicators": selected_indicators,
            "stock_price": stock_price,
            "stock_timeseries": stock_timeseries,
            "company_financials": financials,
            "indicators": indicators,
            "news": news,
            "news_query": news_query,
            "news_summary": summarize_news(news if isinstance(news, dict) else {}),
        }

        signal_bundle = self._build_signal_bundle(raw_bundle)
        return raw_bundle, signal_bundle

    async def _safe_await(self, awaitable: Any) -> dict[str, Any]:
        """Convert client exceptions into structured error payloads."""
        try:
            result = await awaitable
            if isinstance(result, dict):
                return result
            return {"data": result}
        except Exception as exc:
            return {"error": str(exc)}

    def _choose_benchmark(self, symbol: str, financials: dict[str, Any]) -> str:
        """Choose a reasonable benchmark based on market and sector."""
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
        """Select the indicator subset for this analysis."""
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
        """Build the default exploratory news query."""
        company_name = financials.get("company_name")
        if company_name:
            return f"{company_name} stock earnings outlook guidance latest news"
        return f"{symbol} stock earnings outlook guidance latest news"

    def _build_signal_bundle(self, raw_bundle: dict[str, Any]) -> SignalBundle:
        """Normalize raw fetched data into the schema from init.md."""
        symbol = raw_bundle["symbol"]
        company_name = raw_bundle["company_name"]
        signals: list[Signal] = []
        stock_price = raw_bundle.get("stock_price") or {}
        stock_timeseries = raw_bundle.get("stock_timeseries") or {}
        financials = raw_bundle.get("company_financials") or {}
        indicators = raw_bundle.get("indicators") or {}
        news = raw_bundle.get("news") or {}
        snapshot_values = indicators.get("snapshot_values") or {}

        if not stock_price.get("error") and stock_price.get("price") is not None:
            signals.append(
                Signal(
                    signal_id="stock_price",
                    source_type="market_data",
                    source_ref=symbol,
                    timestamp=stock_price.get("timestamp", utc_now()),
                    entities=[symbol, company_name],
                    observed_fact=(
                        f"{symbol} last price is {stock_price['price']} {stock_price.get('currency', 'USD')}, "
                        f"with 1d move {stock_price.get('change_percent', 0):.2f}%."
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
                        f"{symbol} is {stock_snapshot.get('return_20d') or 0:.2f}% over 20 observations "
                        f"and volume is {stock_snapshot.get('volume_ratio_20d') or 0:.2f}x its 20d average."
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
                        f"{company_name} is classified in {financials.get('sector', 'unknown sector')} / "
                        f"{financials.get('industry', 'unknown industry')} with market cap "
                        f"{financials.get('market_cap', 'N/A')} and trailing PE {financials.get('pe_ratio')}."
                    ),
                    confidence=0.9,
                    notes="Source: market_data_server.get_company_financials",
                )
            )

        for indicator_code in raw_bundle["selected_indicators"]:
            indicator_snapshot = snapshot_values.get(indicator_code)
            if not indicator_snapshot:
                continue
            signals.append(
                Signal(
                    signal_id=f"indicator_{indicator_code}",
                    source_type="market_data",
                    source_ref=indicator_code,
                    timestamp=indicator_snapshot.get("as_of", utc_now()),
                    entities=[symbol, indicator_code],
                    observed_fact=(
                        f"{indicator_code} latest value is {indicator_snapshot.get('value')} as of "
                        f"{indicator_snapshot.get('as_of')}."
                    ),
                    confidence=0.9,
                    notes="Source: market_data_server.get_micro_indicator_timeseries",
                )
            )

        for index, article in enumerate((news.get("results") or [])[: self.settings.max_signal_news_items], start=1):
            article_score = safe_float(article.get("score"))
            signals.append(
                Signal(
                    signal_id=f"news_{index}",
                    source_type="news",
                    source_ref=article.get("url", "n/a"),
                    timestamp=article.get("published_date") or article.get("published_at") or utc_now(),
                    entities=[symbol, company_name],
                    observed_fact=f"{article.get('title', 'Untitled')}: {article.get('content', '')[:180]}",
                    confidence=max(0.1, min(0.9, article_score if article_score is not None else 0.75)),
                    notes="Source: tavily_server.search",
                )
            )

        return SignalBundle(signals=signals)


class TensionDetector:
    """Stage 2. Identify anomalies and contradictions across signals."""

    def detect(self, raw_bundle: dict[str, Any]) -> list[Tension]:
        """Produce structured tensions from stock, indicator, and news signals."""
        symbol = raw_bundle["symbol"]
        benchmark_code = raw_bundle["benchmark_code"]
        stock_snapshot = (raw_bundle.get("stock_timeseries") or {}).get("snapshot") or {}
        stock_return_20d = safe_float(stock_snapshot.get("return_20d"))
        stock_return_5d = safe_float(stock_snapshot.get("return_5d"))
        volume_ratio = safe_float(stock_snapshot.get("volume_ratio_20d"))
        daily_change = safe_float(stock_snapshot.get("change_percent"))
        news_summary = raw_bundle.get("news_summary") or {}
        indicators = raw_bundle.get("indicators") or {}

        tensions: list[Tension] = []
        benchmark_series = extract_series(indicators, benchmark_code)
        benchmark_return_20d = return_over_lookback(benchmark_series, 20) or return_over_lookback(
            benchmark_series, 5
        )
        if stock_return_20d is not None and benchmark_return_20d is not None:
            gap = stock_return_20d - benchmark_return_20d
            if abs(gap) >= 8:
                direction = "above" if gap > 0 else "below"
                tensions.append(
                    Tension(
                        tension_id="relative_performance_gap",
                        signals_involved=["stock_timeseries", f"indicator_{benchmark_code}"],
                        description=(
                            f"{symbol} 20d return is {stock_return_20d:.2f}%, which is {abs(gap):.2f}pp "
                            f"{direction} {benchmark_code}."
                        ),
                        tension_type="anomaly",
                        interesting_because=(
                            "A large benchmark gap suggests something more structural than a normal market drift."
                        ),
                        priority=min(0.95, 0.55 + abs(gap) / 20),
                    )
                )

        if volume_ratio is not None and daily_change is not None and volume_ratio >= 1.8 and abs(daily_change) >= 3:
            tensions.append(
                Tension(
                    tension_id="volume_price_shock",
                    signals_involved=["stock_timeseries"],
                    description=f"{symbol} moved {daily_change:.2f}% on {volume_ratio:.2f}x normal volume.",
                    tension_type="unexpected_cooccurrence",
                    interesting_because="Abnormal volume often marks positioning stress or a catalyst repricing.",
                    priority=min(0.9, 0.55 + volume_ratio / 5),
                )
            )

        vix_series = extract_series(indicators, "vix")
        hy_series = extract_series(indicators, "us_hy_oas")
        usdkrw_series = extract_series(indicators, "kr_usdkrw") or extract_series(indicators, "usd_krw")

        _vix_date, vix_value = latest_point(vix_series)
        vix_change = pct_change_from_previous(vix_series)
        hy_delta = delta_from_previous(hy_series)
        fx_change_20d = return_over_lookback(usdkrw_series, 20) or return_over_lookback(usdkrw_series, 5)

        if (vix_value is not None and vix_value >= 20) or (vix_change is not None and vix_change >= 15):
            tensions.append(
                Tension(
                    tension_id="volatility_stress",
                    signals_involved=["indicator_vix", "stock_timeseries"],
                    description=(
                        f"Equity volatility is elevated with VIX at {vix_value:.2f} and recent change "
                        f"{(vix_change or 0):.2f}%."
                    ),
                    tension_type="unexpected_cooccurrence",
                    interesting_because="Higher implied volatility can dominate stock-specific narratives.",
                    priority=0.72,
                )
            )

        if hy_delta is not None and hy_delta >= 0.15:
            tensions.append(
                Tension(
                    tension_id="credit_spread_widening",
                    signals_involved=["indicator_us_hy_oas", "stock_timeseries"],
                    description=f"US HY OAS widened by {hy_delta:.2f} from the previous observation.",
                    tension_type="anomaly",
                    interesting_because="Credit widening often leads or confirms risk-off pressure in equities.",
                    priority=0.68,
                )
            )

        if is_korean_symbol(symbol) and fx_change_20d is not None and fx_change_20d >= 2:
            tensions.append(
                Tension(
                    tension_id="fx_pressure",
                    signals_involved=["indicator_kr_usdkrw", "stock_timeseries"],
                    description=f"USD/KRW rose {fx_change_20d:.2f}% over the recent window.",
                    tension_type="anomaly",
                    interesting_because="KRW weakness can tighten financial conditions for Korea-linked risk assets.",
                    priority=0.64,
                )
            )

        news_bias = news_summary.get("bias", "neutral")
        if stock_return_5d is not None and news_bias in {"positive", "negative"}:
            if news_bias == "negative" and stock_return_5d >= 3:
                tensions.append(
                    Tension(
                        tension_id="news_price_divergence_positive_price",
                        signals_involved=["stock_timeseries", "news_1"],
                        description=(
                            f"News flow is skewed negative, but {symbol} is still up {stock_return_5d:.2f}% "
                            "over the recent 5d window."
                        ),
                        tension_type="contradiction",
                        interesting_because="Price resilience against bad news can imply a stronger hidden driver.",
                        priority=0.7,
                    )
                )
            if news_bias == "positive" and stock_return_5d <= -3:
                tensions.append(
                    Tension(
                        tension_id="news_price_divergence_negative_price",
                        signals_involved=["stock_timeseries", "news_1"],
                        description=(
                            f"News flow is skewed positive, but {symbol} is down {abs(stock_return_5d):.2f}% "
                            "over the recent 5d window."
                        ),
                        tension_type="contradiction",
                        interesting_because="Failure to respond to good news often points to a deeper hidden constraint.",
                        priority=0.74,
                    )
                )

        if not tensions:
            tensions.append(
                Tension(
                    tension_id="limited_signal_break",
                    signals_involved=["stock_timeseries"],
                    description="Visible stock, indicator, and news signals are broadly aligned right now.",
                    tension_type="other",
                    interesting_because="The current data does not yet show a strong structural break.",
                    priority=0.35,
                )
            )

        return sorted(tensions, key=lambda item: item.priority, reverse=True)


class HypothesisGenerator:
    """Stage 3. Turn tensions into hidden-context candidates."""

    def generate(self, raw_bundle: dict[str, Any], tensions: list[Tension]) -> list[Hypothesis]:
        """Create ranked candidate hypotheses."""
        symbol = raw_bundle["symbol"]
        company_name = raw_bundle["company_name"]
        benchmark_code = raw_bundle["benchmark_code"]
        news_bias = (raw_bundle.get("news_summary") or {}).get("bias", "neutral")
        tension_ids = {tension.tension_id for tension in tensions}
        top_tensions = [tension.tension_id for tension in tensions[:3]]

        hypotheses: list[Hypothesis] = []

        if {"volatility_stress", "credit_spread_widening", "fx_pressure"} & tension_ids:
            hypotheses.append(
                Hypothesis(
                    hypothesis_id="macro_regime_pressure",
                    hypothesis_family="macro_regime_pressure",
                    statement=(
                        f"{company_name} is being priced through a macro risk regime more than through "
                        "company-specific news alone."
                    ),
                    explains=top_tensions,
                    supporting_logic=(
                        "Cross-asset stress signals are rising at the same time as the stock's positioning "
                        "needs to be explained. That makes macro conditions a plausible hidden common cause."
                    ),
                    support_needed=[
                        "Evidence of demand/rate/credit stress in company or sector news",
                        "Further confirmation from VIX, HY spreads, FX, or benchmark weakness",
                    ],
                    refutation_signals=[
                        f"{symbol} re-couples with {benchmark_code} while macro stress eases",
                        "A strong company-specific catalyst overrides the broader backdrop",
                    ],
                    priority=0.82,
                )
            )

        if "relative_performance_gap" in tension_ids and news_bias == "negative":
            hypotheses.append(
                Hypothesis(
                    hypothesis_id="company_specific_headwind",
                    hypothesis_family="company_specific_headwind",
                    statement=f"A company-specific headwind is dominating the surface story for {company_name}.",
                    explains=top_tensions,
                    supporting_logic=(
                        "Relative weakness together with negative news flow is more consistent with an "
                        "idiosyncratic issue than with a pure market beta move."
                    ),
                    support_needed=[
                        "Targeted reporting on guidance, regulation, product, litigation, or execution issues",
                        "Continued underperformance on company-specific headlines",
                    ],
                    refutation_signals=[
                        "Sector peers show the same weakness with similar timing",
                        "Fresh positive company catalysts reverse the relative underperformance",
                    ],
                    priority=0.78,
                )
            )

        if "relative_performance_gap" in tension_ids and news_bias == "positive":
            hypotheses.append(
                Hypothesis(
                    hypothesis_id="company_specific_strength",
                    hypothesis_family="company_specific_strength",
                    statement=f"An idiosyncratic catalyst is attracting capital into {company_name}.",
                    explains=top_tensions,
                    supporting_logic=(
                        "Outperformance plus positive news flow suggests the stock may have a real catalyst "
                        "that is stronger than the broad market backdrop."
                    ),
                    support_needed=[
                        "Evidence of estimate upgrades, demand upside, contract wins, or product momentum",
                        "Persistent relative strength versus the benchmark on normal-to-high volume",
                    ],
                    refutation_signals=[
                        "Outperformance fades once short-term headlines pass",
                        "The news flow is mostly generic sector optimism rather than company-specific proof",
                    ],
                    priority=0.76,
                )
            )

        if "news_price_divergence_positive_price" in tension_ids or "news_price_divergence_negative_price" in tension_ids:
            hypotheses.append(
                Hypothesis(
                    hypothesis_id="positioning_ahead_of_confirmation",
                    hypothesis_family="positioning_ahead_of_confirmation",
                    statement=f"Positioning in {company_name} may be ahead of fundamental confirmation.",
                    explains=top_tensions,
                    supporting_logic=(
                        "When price action and news flow point in opposite directions, the market may be "
                        "trading expectations rather than verified fundamentals."
                    ),
                    support_needed=[
                        "Evidence that expectations, valuation, or momentum are being discussed explicitly",
                        "A catalyst window where the narrative must soon be validated",
                    ],
                    refutation_signals=[
                        "Subsequent data validates the price action quickly",
                        "The apparent divergence disappears once later information is incorporated",
                    ],
                    priority=0.72,
                )
            )

        if not hypotheses:
            hypotheses.append(
                Hypothesis(
                    hypothesis_id="mixed_signal_unresolved",
                    hypothesis_family="mixed_signal_unresolved",
                    statement=f"The current signal set for {company_name} is still structurally unresolved.",
                    explains=top_tensions,
                    supporting_logic=(
                        "There are not enough strong cross-signal breaks to justify a narrower hidden-context view yet."
                    ),
                    support_needed=[
                        "A clearer benchmark gap, macro stress break, or company-specific catalyst",
                        "More recent news that sharpens the direction of the surface signals",
                    ],
                    refutation_signals=[
                        "A dominant tension quickly emerges and aligns market data with fresh news",
                    ],
                    priority=0.45,
                    status="unresolved",
                )
            )

        return sorted(hypotheses, key=lambda item: item.priority, reverse=True)


class HypothesisTester:
    """Stage 4. Perform targeted evidence expansion."""

    def __init__(self, tavily_client: TavilySearchClient) -> None:
        self.tavily_client = tavily_client

    async def test(
        self,
        raw_bundle: dict[str, Any],
        hypotheses: list[Hypothesis],
        request: AnalysisRequest,
    ) -> list[HypothesisTest]:
        """Search targeted evidence for each hypothesis."""
        tests: list[HypothesisTest] = []
        for hypothesis in hypotheses[:3]:
            query = self._build_query(raw_bundle, hypothesis)
            try:
                result = await self.tavily_client.search_news(
                    query=query,
                    max_results=min(request.max_news_results, 5),
                    days=request.news_days,
                    topic="finance",
                    search_depth="advanced",
                )
                articles = result.get("results") or []
                support_keywords, refute_keywords = self._keyword_sets(hypothesis.hypothesis_family)
                supporting_evidence, refuting_evidence = self._assess_articles(
                    articles,
                    support_keywords,
                    refute_keywords,
                )
                status, confidence = self._score_test(supporting_evidence, refuting_evidence)
                tests.append(
                    HypothesisTest(
                        hypothesis_id=hypothesis.hypothesis_id,
                        status=status,
                        confidence=confidence,
                        targeted_queries=[query],
                        supporting_evidence=supporting_evidence[:3],
                        refuting_evidence=refuting_evidence[:3],
                        unresolved_gaps=self._build_gaps(status, articles),
                    )
                )
            except Exception as exc:
                tests.append(
                    HypothesisTest(
                        hypothesis_id=hypothesis.hypothesis_id,
                        status="unresolved",
                        confidence=0.2,
                        targeted_queries=[query],
                        unresolved_gaps=[f"Targeted retrieval failed: {exc}"],
                    )
                )
        return tests

    def _build_query(self, raw_bundle: dict[str, Any], hypothesis: Hypothesis) -> str:
        """Build a hypothesis-driven Tavily query."""
        company_name = raw_bundle["company_name"]
        sector = raw_bundle.get("company_financials", {}).get("sector", "")
        if hypothesis.hypothesis_family == "macro_regime_pressure":
            return f"{company_name} {sector} demand rates credit outlook guidance macro risk"
        if hypothesis.hypothesis_family == "company_specific_headwind":
            return f"{company_name} earnings guidance lawsuit delay recall downgrade investigation"
        if hypothesis.hypothesis_family == "company_specific_strength":
            return f"{company_name} upgrade contract order demand guidance beat latest news"
        if hypothesis.hypothesis_family == "positioning_ahead_of_confirmation":
            return f"{company_name} valuation momentum expectations rally downgrade upgrade narrative"
        return f"{company_name} latest stock news outlook"

    def _keyword_sets(self, family: str) -> tuple[set[str], set[str]]:
        """Return support/refute keyword sets per hypothesis family."""
        if family == "macro_regime_pressure":
            return (
                {
                    "macro",
                    "rates",
                    "yield",
                    "slowdown",
                    "credit",
                    "fx",
                    "tariff",
                    "uncertainty",
                    "inventory",
                },
                {
                    "raises guidance",
                    "strong demand",
                    "record",
                    "contract",
                    "approval",
                    "upgrade",
                },
            )
        if family == "company_specific_headwind":
            return (
                {
                    "guidance cut",
                    "miss",
                    "lawsuit",
                    "probe",
                    "investigation",
                    "delay",
                    "recall",
                    "downgrade",
                    "margin pressure",
                },
                {
                    "beat",
                    "raises guidance",
                    "upgrade",
                    "partnership",
                    "record",
                },
            )
        if family == "company_specific_strength":
            return (
                {
                    "beat",
                    "upgrade",
                    "raises guidance",
                    "partnership",
                    "contract",
                    "record",
                    "strong demand",
                },
                {
                    "guidance cut",
                    "downgrade",
                    "lawsuit",
                    "delay",
                    "recall",
                    "weak demand",
                },
            )
        if family == "positioning_ahead_of_confirmation":
            return (
                {"valuation", "momentum", "expectations", "rally", "crowded", "multiple"},
                {"contract", "approval", "beat", "record", "guidance raise", "new order"},
            )
        return (set(), set())

    def _assess_articles(
        self,
        articles: list[dict[str, Any]],
        support_keywords: set[str],
        refute_keywords: set[str],
    ) -> tuple[list[str], list[str]]:
        """Classify targeted article snippets into support vs refute evidence."""
        supporting_evidence: list[str] = []
        refuting_evidence: list[str] = []
        for article in articles:
            text = f"{article.get('title', '')} {article.get('content', '')}".lower()
            support_hits = [keyword for keyword in support_keywords if keyword in text]
            refute_hits = [keyword for keyword in refute_keywords if keyword in text]
            label = compact_article(article)
            if support_hits and len(support_hits) >= len(refute_hits):
                supporting_evidence.append(f"{label}: matched {', '.join(support_hits[:3])}")
            elif refute_hits:
                refuting_evidence.append(f"{label}: matched {', '.join(refute_hits[:3])}")
        return supporting_evidence, refuting_evidence

    def _score_test(
        self,
        supporting_evidence: list[str],
        refuting_evidence: list[str],
    ) -> tuple[str, float]:
        """Translate article evidence into status and confidence."""
        if len(supporting_evidence) >= 2 and len(supporting_evidence) > len(refuting_evidence):
            return "supported", min(0.9, 0.55 + len(supporting_evidence) * 0.1)
        if len(refuting_evidence) >= 2 and len(refuting_evidence) > len(supporting_evidence):
            return "rejected", min(0.85, 0.5 + len(refuting_evidence) * 0.1)
        if supporting_evidence:
            return "weak", min(0.7, 0.45 + len(supporting_evidence) * 0.08)
        return "unresolved", 0.3

    def _build_gaps(self, status: str, articles: list[dict[str, Any]]) -> list[str]:
        """Report what is still missing after targeted retrieval."""
        if not articles:
            return ["No targeted articles were returned."]
        if status == "unresolved":
            return ["Articles did not contain decisive support/refutation terms."]
        return []


def pick_top_hypothesis(
    hypotheses: list[Hypothesis],
    tests: list[HypothesisTest],
) -> Hypothesis | None:
    """Pick the best working hypothesis after targeted testing."""
    if not hypotheses:
        return None

    test_map = {test.hypothesis_id: test for test in tests}
    status_rank = {"supported": 4, "weak": 3, "unresolved": 2, "candidate": 1, "rejected": 0}

    def hypothesis_key(hypothesis: Hypothesis) -> tuple[int, float, float]:
        test = test_map.get(hypothesis.hypothesis_id)
        effective_status = test.status if test else hypothesis.status
        confidence = test.confidence if test else 0.0
        return (status_rank.get(effective_status, 0), confidence, hypothesis.priority)

    return max(hypotheses, key=hypothesis_key)


class WeakLinkFinder:
    """Stage 5. Identify trigger thresholds and fragile points."""

    def find(
        self,
        raw_bundle: dict[str, Any],
        hypotheses: list[Hypothesis],
        tests: list[HypothesisTest],
    ) -> list[WeakLink]:
        """Return the most relevant weak link implied by the best hypothesis."""
        top_hypothesis = pick_top_hypothesis(hypotheses, tests)
        if top_hypothesis is None:
            return []

        test_map = {test.hypothesis_id: test for test in tests}
        confidence = test_map.get(
            top_hypothesis.hypothesis_id,
            HypothesisTest(
                hypothesis_id=top_hypothesis.hypothesis_id,
                status="unresolved",
                confidence=0.3,
            ),
        ).confidence

        symbol = raw_bundle["symbol"]
        benchmark_code = raw_bundle["benchmark_code"]
        indicators = raw_bundle.get("indicators") or {}
        vix_series = extract_series(indicators, "vix")
        hy_series = extract_series(indicators, "us_hy_oas")
        _vix_date, vix_value = latest_point(vix_series)
        _hy_date, hy_value = latest_point(hy_series)

        if top_hypothesis.hypothesis_family == "macro_regime_pressure":
            thresholds = []
            if vix_value is not None:
                thresholds.append(f"VIX sustains above {max(20, round(vix_value + 2)):.0f}")
            if hy_value is not None:
                thresholds.append(f"US HY OAS widens above {hy_value + 0.25:.2f}")
            thresholds.append(f"{symbol} fails to re-couple with {benchmark_code}")
            return [
                WeakLink(
                    weak_link_id="macro_weak_link",
                    description="Risk sentiment and funding conditions are the narrowest constraint.",
                    related_hypothesis_id=top_hypothesis.hypothesis_id,
                    why_fragile=(
                        "If volatility and credit conditions worsen further, the stock can reprice even without a new company headline."
                    ),
                    threshold_candidates=thresholds,
                    impact_if_triggered=f"{symbol} is likely to remain under pressure versus {benchmark_code}.",
                    confidence=confidence,
                )
            ]

        if top_hypothesis.hypothesis_family == "company_specific_headwind":
            return [
                WeakLink(
                    weak_link_id="company_headwind_weak_link",
                    description="The next company-specific catalyst window is the fragile node.",
                    related_hypothesis_id=top_hypothesis.hypothesis_id,
                    why_fragile=(
                        "Relative weakness will harden into a structural problem if the next guidance, product, or legal update is negative."
                    ),
                    threshold_candidates=[
                        "Next earnings/guidance confirms weaker demand or margins",
                        "Another abnormal down-volume move appears on company news",
                        f"Relative return versus {benchmark_code} stays materially negative",
                    ],
                    impact_if_triggered="Analyst estimate cuts and a deeper relative drawdown become more likely.",
                    confidence=confidence,
                )
            ]

        if top_hypothesis.hypothesis_family == "company_specific_strength":
            return [
                WeakLink(
                    weak_link_id="company_strength_weak_link",
                    description="The market now needs hard confirmation of the positive company thesis.",
                    related_hypothesis_id=top_hypothesis.hypothesis_id,
                    why_fragile=(
                        "Outperformance can persist only if the next company event validates the upside narrative."
                    ),
                    threshold_candidates=[
                        "Next update confirms stronger demand, orders, or guidance",
                        "Relative strength versus the benchmark stays positive on healthy volume",
                        "Positive news remains company-specific rather than broad sector noise",
                    ],
                    impact_if_triggered="Selective rerating can continue, with capital rotating into the stock.",
                    confidence=confidence,
                )
            ]

        return [
            WeakLink(
                weak_link_id="positioning_weak_link",
                description="Narrative positioning must soon be validated by fundamentals.",
                related_hypothesis_id=top_hypothesis.hypothesis_id,
                why_fragile="If confirmation does not arrive quickly, excess positioning can unwind abruptly.",
                threshold_candidates=[
                    "The next catalyst fails to confirm the current price narrative",
                    f"Relative return versus {benchmark_code} gives back recent gains",
                    "News flow remains mixed while volatility rises",
                ],
                impact_if_triggered="Momentum-driven positioning can unwind faster than the surface story implies.",
                confidence=max(confidence, 0.4),
            )
        ]


class PropagationMapper:
    """Stage 5 extension. Map what propagates after the weak link breaks."""

    def map(
        self,
        raw_bundle: dict[str, Any],
        hypotheses: list[Hypothesis],
        weak_links: list[WeakLink],
        tests: list[HypothesisTest],
    ) -> list[PropagationPath]:
        """Return first and second-order consequence paths."""
        top_hypothesis = pick_top_hypothesis(hypotheses, tests)
        if not top_hypothesis or not weak_links:
            return []

        symbol = raw_bundle["symbol"]
        benchmark_code = raw_bundle["benchmark_code"]
        sector = raw_bundle.get("company_financials", {}).get("sector") or "sector peers"
        confidence = weak_links[0].confidence

        if top_hypothesis.hypothesis_family == "macro_regime_pressure":
            return [
                PropagationPath(
                    path_id="macro_path",
                    trigger=weak_links[0].threshold_candidates[0],
                    first_order_effect=f"{symbol} underperforms {benchmark_code} as multiples compress.",
                    second_order_effect=(
                        "Risk appetite weakens further, and analysts lean more heavily on macro sensitivity in their revisions."
                    ),
                    downstream_targets=[symbol, benchmark_code, sector],
                    time_horizon="short",
                    confidence=confidence,
                )
            ]

        if top_hypothesis.hypothesis_family == "company_specific_headwind":
            return [
                PropagationPath(
                    path_id="company_headwind_path",
                    trigger=weak_links[0].threshold_candidates[0],
                    first_order_effect=f"{symbol} gaps lower and analysts revise expectations down.",
                    second_order_effect="Suppliers, peers, and narrative sentiment absorb the read-through.",
                    downstream_targets=[symbol, sector, benchmark_code],
                    time_horizon="short",
                    confidence=confidence,
                )
            ]

        if top_hypothesis.hypothesis_family == "company_specific_strength":
            return [
                PropagationPath(
                    path_id="company_strength_path",
                    trigger=weak_links[0].threshold_candidates[0],
                    first_order_effect=f"{symbol} sustains relative strength and pulls capital from weaker peers.",
                    second_order_effect="Positive read-through spreads selectively across the same sector/theme.",
                    downstream_targets=[symbol, sector, benchmark_code],
                    time_horizon="short",
                    confidence=confidence,
                )
            ]

        return [
            PropagationPath(
                path_id="positioning_path",
                trigger=weak_links[0].threshold_candidates[0],
                first_order_effect=f"{symbol} loses momentum and excess positioning starts to unwind.",
                second_order_effect="Crowded peers or adjacent narrative trades also face pressure.",
                downstream_targets=[symbol, benchmark_code, sector],
                time_horizon="immediate",
                confidence=confidence,
            )
        ]


class CriticValidator:
    """Guardrail layer to challenge overconfidence."""

    def assess(
        self,
        raw_bundle: dict[str, Any],
        tensions: list[Tension],
        tests: list[HypothesisTest],
    ) -> tuple[str, list[str]]:
        """Produce confidence label plus invalidators."""
        invalidators: list[str] = []
        indicator_count = len((raw_bundle.get("indicators") or {}).get("snapshot_values") or {})
        news_count = (raw_bundle.get("news_summary") or {}).get("count", 0)
        supported_tests = [test for test in tests if test.status == "supported"]

        if indicator_count < 5:
            invalidators.append("Too few usable indicators were available to build a strong cross-signal view.")
        if news_count < 3:
            invalidators.append("Recent news coverage was thin, so narrative validation is limited.")
        if not supported_tests:
            invalidators.append("No hypothesis received strong targeted confirmation from hypothesis-driven retrieval.")
        if any(test.status == "rejected" for test in tests):
            invalidators.append("At least one plausible alternate explanation found refuting evidence.")
        if tensions and tensions[0].tension_id == "limited_signal_break":
            invalidators.append("Current signals do not yet show a decisive structural break.")

        if supported_tests and len(tensions) >= 3 and indicator_count >= 6 and news_count >= 4:
            return "high", invalidators
        if supported_tests or len(tensions) >= 2:
            return "medium", invalidators
        return "low", invalidators


class TranslatorNotifier:
    """Stage 6. Convert internal state into user-facing structural insight."""

    def translate(
        self,
        raw_bundle: dict[str, Any],
        hypotheses: list[Hypothesis],
        tests: list[HypothesisTest],
        weak_links: list[WeakLink],
        propagation_paths: list[PropagationPath],
        confidence_level: str,
        invalidators: list[str],
    ) -> tuple[FinalInsight, str, str]:
        """Produce final insight schema plus concise and long-form narratives."""
        symbol = raw_bundle["symbol"]
        company_name = raw_bundle["company_name"]
        benchmark_code = raw_bundle["benchmark_code"]
        stock_snapshot = (raw_bundle.get("stock_timeseries") or {}).get("snapshot") or {}
        stock_return_20d = safe_float(stock_snapshot.get("return_20d"))
        benchmark_series = extract_series(raw_bundle.get("indicators") or {}, benchmark_code)
        benchmark_return_20d = return_over_lookback(benchmark_series, 20) or return_over_lookback(
            benchmark_series, 5
        )
        news_summary = raw_bundle.get("news_summary") or {}

        top_hypothesis = pick_top_hypothesis(hypotheses, tests)
        top_test = next(
            (
                test
                for test in tests
                if top_hypothesis and test.hypothesis_id == top_hypothesis.hypothesis_id
            ),
            None,
        )
        top_weak_link = weak_links[0] if weak_links else None
        top_path = propagation_paths[0] if propagation_paths else None

        surface_parts = [
            (
                f"{company_name} ({symbol}) recent 20d return is {stock_return_20d:.2f}%."
                if stock_return_20d is not None
                else f"{company_name} ({symbol}) stock move is partially available."
            ),
            (
                f"{benchmark_code} moved {benchmark_return_20d:.2f}% over a similar window."
                if benchmark_return_20d is not None
                else f"{benchmark_code} benchmark move is only partially available."
            ),
            f"Recent news flow is {news_summary.get('bias', 'neutral')} across {news_summary.get('count', 0)} items.",
        ]

        if top_test and top_test.supporting_evidence and top_hypothesis:
            explanation = f"{top_hypothesis.supporting_logic} Targeted evidence includes: {top_test.supporting_evidence[0]}"
        elif top_hypothesis:
            explanation = top_hypothesis.supporting_logic
        else:
            explanation = "The signal set remains weakly specified and requires more evidence."

        monitor_next = [
            benchmark_code,
            "vix",
            "us_hy_oas",
            f"{symbol} relative strength vs {benchmark_code}",
            f"{company_name} news on earnings, guidance, regulation, and demand",
        ]

        final_insight = FinalInsight(
            surface_summary=" ".join(surface_parts),
            hidden_context=top_hypothesis.statement if top_hypothesis else "Unresolved hidden context.",
            best_explanation=explanation,
            weakest_point=top_weak_link.description if top_weak_link else "No single fragile node is validated yet.",
            trigger_conditions=top_weak_link.threshold_candidates if top_weak_link else ["Await a clearer catalyst or macro break."],
            propagation_path=[
                top_path.trigger,
                top_path.first_order_effect,
                top_path.second_order_effect,
            ]
            if top_path
            else ["No high-confidence propagation path is available yet."],
            monitor_next=monitor_next,
            confidence_level=confidence_level,
            invalidators=invalidators,
        )

        if invalidators:
            narrative = (
                f"Best current inference: {final_insight.hidden_context} "
                f"The weak point is {final_insight.weakest_point.lower()} "
                f"Confidence is {confidence_level}, and this view should be invalidated if {invalidators[0].lower()}"
            )
        else:
            narrative = f"Best current inference: {final_insight.hidden_context} Confidence is {confidence_level}."

        report_text = "\n".join(
            [
                "## Summary",
                final_insight.hidden_context,
                "",
                "## Evidence",
                f"{final_insight.surface_summary} {final_insight.best_explanation}",
                "",
                "## Fragility",
                (
                    f"The main weak point is {final_insight.weakest_point}. "
                    f"Invalidation would likely come from {final_insight.invalidators[0]}."
                    if final_insight.invalidators
                    else f"The main weak point is {final_insight.weakest_point}."
                ),
                "",
                "## What To Monitor",
                "; ".join(final_insight.monitor_next[:4]),
            ]
        )

        return final_insight, narrative, report_text


class HiddenContextOrchestrator:
    """End-to-end hidden context discovery orchestrator."""

    def __init__(
        self,
        market_client: MarketDataClient,
        tavily_client: TavilySearchClient,
        settings: Settings,
    ) -> None:
        self.market_client = market_client
        self.tavily_client = tavily_client
        self.settings = settings
        self.signal_collector = SignalCollector(market_client, tavily_client, settings)
        self.tension_detector = TensionDetector()
        self.hypothesis_generator = HypothesisGenerator()
        self.hypothesis_tester = HypothesisTester(tavily_client)
        self.weak_link_finder = WeakLinkFinder()
        self.propagation_mapper = PropagationMapper()
        self.critic = CriticValidator()
        self.translator = TranslatorNotifier()

    async def analyze(self, request: AnalysisRequest) -> AnalysisResponse:
        """Run the full pipeline."""
        raw_bundle, signal_bundle = await self.signal_collector.collect(request)
        tensions = self.tension_detector.detect(raw_bundle)
        hypotheses = self.hypothesis_generator.generate(raw_bundle, tensions)
        tests = await self.hypothesis_tester.test(raw_bundle, hypotheses, request)

        test_map = {test.hypothesis_id: test for test in tests}
        for hypothesis in hypotheses:
            if hypothesis.hypothesis_id in test_map:
                hypothesis.status = test_map[hypothesis.hypothesis_id].status

        weak_links = self.weak_link_finder.find(raw_bundle, hypotheses, tests)
        propagation_paths = self.propagation_mapper.map(raw_bundle, hypotheses, weak_links, tests)
        confidence_level, invalidators = self.critic.assess(raw_bundle, tensions, tests)
        final_insight, narrative, report_text = self.translator.translate(
            raw_bundle,
            hypotheses,
            tests,
            weak_links,
            propagation_paths,
            confidence_level,
            invalidators,
        )

        return AnalysisResponse(
            analysis_id=f"analysis-{uuid.uuid4().hex[:10]}",
            generated_at=utc_now(),
            input=request,
            signal_bundle=signal_bundle,
            tensions=tensions,
            hypotheses=hypotheses,
            hypothesis_tests=tests,
            weak_links=weak_links,
            propagation_paths=propagation_paths,
            final_insight=final_insight,
            narrative=narrative,
            report_text=report_text,
            diagnostics={
                "symbol": raw_bundle["symbol"],
                "benchmark_code": raw_bundle["benchmark_code"],
                "selected_indicators": raw_bundle["selected_indicators"],
                "news_query": raw_bundle["news_query"],
                "news_summary": raw_bundle["news_summary"],
                "downstream_errors": {
                    "stock_price": raw_bundle["stock_price"].get("error"),
                    "stock_timeseries": raw_bundle["stock_timeseries"].get("error"),
                    "company_financials": raw_bundle["company_financials"].get("error"),
                    "indicators": raw_bundle["indicators"].get("error"),
                    "news": raw_bundle["news"].get("error"),
                },
            },
        )
