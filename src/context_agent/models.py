"""Structured data contracts for the hidden context pipeline."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class AnalysisRequest(BaseModel):
    """User input for a single hidden-context analysis run."""

    symbol: str = Field(..., description="Ticker symbol such as AAPL or 005930")
    indicators: list[str] | None = Field(
        default=None,
        description="Optional explicit indicator list from indicator_list.py",
    )
    stock_period: str = Field(default="3mo", description="Period for stock timeseries")
    indicator_period: str = Field(default="6mo", description="Period for indicator timeseries")
    news_query: str | None = Field(default=None, description="Optional Tavily query override")
    news_days: int = Field(default=14, ge=1, le=90)
    max_news_results: int = Field(default=6, ge=1, le=15)


class Signal(BaseModel):
    """Single normalized surface signal."""

    signal_id: str
    source_type: str
    source_ref: str
    timestamp: str
    entities: list[str]
    observed_fact: str
    confidence: float
    notes: str | None = None


class SignalBundle(BaseModel):
    """Collected heterogeneous surface signals."""

    signals: list[Signal] = Field(default_factory=list)


class Tension(BaseModel):
    """Detected tension across surface signals."""

    tension_id: str
    signals_involved: list[str]
    description: str
    tension_type: Literal[
        "contradiction",
        "anomaly",
        "unexpected_cooccurrence",
        "missing_link",
        "timing_mismatch",
        "other",
    ]
    interesting_because: str
    priority: float


class Hypothesis(BaseModel):
    """Candidate hidden-context explanation."""

    hypothesis_id: str
    statement: str
    explains: list[str]
    supporting_logic: str
    support_needed: list[str]
    refutation_signals: list[str]
    priority: float
    status: Literal["candidate", "supported", "weak", "rejected", "unresolved"] = "candidate"
    hypothesis_family: str = "generic"


class HypothesisTest(BaseModel):
    """Targeted evidence expansion result for a hypothesis."""

    hypothesis_id: str
    status: Literal["supported", "weak", "rejected", "unresolved"]
    confidence: float
    targeted_queries: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    refuting_evidence: list[str] = Field(default_factory=list)
    unresolved_gaps: list[str] = Field(default_factory=list)


class WeakLink(BaseModel):
    """Most fragile point implied by a supported hypothesis."""

    weak_link_id: str
    description: str
    related_hypothesis_id: str
    why_fragile: str
    threshold_candidates: list[str]
    impact_if_triggered: str
    confidence: float


class PropagationPath(BaseModel):
    """Expected first and second order consequences."""

    path_id: str
    trigger: str
    first_order_effect: str
    second_order_effect: str
    downstream_targets: list[str]
    time_horizon: Literal["immediate", "short", "medium", "long"]
    confidence: float


class FinalInsight(BaseModel):
    """User-facing structural insight."""

    surface_summary: str
    hidden_context: str
    best_explanation: str
    weakest_point: str
    trigger_conditions: list[str]
    propagation_path: list[str]
    monitor_next: list[str]
    confidence_level: Literal["low", "medium", "high"]
    invalidators: list[str]


class AnalysisResponse(BaseModel):
    """Full hidden-context analysis payload."""

    analysis_id: str
    generated_at: str
    input: AnalysisRequest
    signal_bundle: SignalBundle
    tensions: list[Tension]
    hypotheses: list[Hypothesis]
    hypothesis_tests: list[HypothesisTest]
    weak_links: list[WeakLink]
    propagation_paths: list[PropagationPath]
    final_insight: FinalInsight
    narrative: str
    report_text: str
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class LLMFollowUpPlan(BaseModel):
    """Compact plan for targeted validation retrieval."""

    leading_hypotheses: list[str] = Field(default_factory=list)
    targeted_queries: list[str] = Field(default_factory=list)


class LLMAnalysisPayload(BaseModel):
    """Structured JSON payload expected back from the LLM analyzer."""

    important_signal_ids: list[str] = Field(default_factory=list)
    tensions: list[Tension]
    hypotheses: list[Hypothesis]
    hypothesis_tests: list[HypothesisTest]
    weak_links: list[WeakLink]
    propagation_paths: list[PropagationPath]
    final_insight: FinalInsight
    narrative: str
    report_text: str
