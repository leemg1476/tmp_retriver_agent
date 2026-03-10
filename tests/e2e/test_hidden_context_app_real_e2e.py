"""Real-data E2E coverage for hidden_context_app."""

from __future__ import annotations

import json
import os
from pathlib import Path
from time import perf_counter

import pytest


pytestmark = [pytest.mark.e2e, pytest.mark.slow, pytest.mark.asyncio]


if os.getenv("EXPECT_ANALYSIS_ENGINE") == "llm_mcp" and "USE_LLM_ANALYZER" not in os.environ:
    os.environ["USE_LLM_ANALYZER"] = "1"


REAL_DATA_CASES = [
    {
        "case_id": "aapl_platform",
        "symbol": "AAPL",
        "expected_benchmark": "us_nasdaq_index",
    },
    {
        "case_id": "nvda_semiconductor",
        "symbol": "NVDA",
        "expected_benchmark": "us_sox_index",
        "expected_indicator": "us_semiconductor_etf_soxx",
    },
    {
        "case_id": "tsla_high_beta",
        "symbol": "TSLA",
        "expected_benchmark": "us_snp500_index",
    },
    {
        "case_id": "jpm_financials",
        "symbol": "JPM",
        "expected_benchmark": "us_snp500_index",
        "expected_indicator": "us_financial_sector_etf",
    },
    {
        "case_id": "xom_energy",
        "symbol": "XOM",
        "expected_benchmark": "us_snp500_index",
        "expected_indicator": "us_energy_sector_etf",
    },
]


def _run_dir() -> Path | None:
    """Return the optional directory used to persist real E2E payloads."""
    raw = os.getenv("REAL_E2E_RUN_DIR")
    if not raw:
        return None
    path = Path(raw)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _save_case_artifact(case_id: str, payload: dict) -> None:
    """Persist one real-data case payload for later reporting."""
    run_dir = _run_dir()
    if run_dir is None:
        return
    artifact_path = run_dir / f"{case_id}.json"
    artifact_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


async def _assert_analysis_payload(payload: dict, case: dict) -> None:
    """Validate the minimum structure expected from a real end-to-end run."""
    expected_engine = os.getenv("EXPECT_ANALYSIS_ENGINE")
    expected_model = os.getenv("OPENAI_MODEL", "gpt-5-mini")
    symbol = case["symbol"]

    assert payload["input"]["symbol"] == symbol
    assert payload["analysis_id"].startswith("analysis-")
    assert len(payload["signal_bundle"]["signals"]) >= 6
    assert len(payload["tensions"]) >= 1
    assert len(payload["hypotheses"]) >= 1
    assert payload["final_insight"]["hidden_context"].strip()
    assert payload["final_insight"]["best_explanation"].strip()
    assert len(payload["final_insight"]["monitor_next"]) >= 3
    assert payload["final_insight"]["confidence_level"] in {"low", "medium", "high"}
    assert payload["report_text"].strip()
    assert payload["diagnostics"]["downstream_errors"]["stock_price"] is None
    assert payload["diagnostics"]["downstream_errors"]["stock_timeseries"] is None
    assert payload["diagnostics"]["downstream_errors"]["company_financials"] is None
    assert payload["diagnostics"]["downstream_errors"]["indicators"] is None
    assert payload["diagnostics"]["downstream_errors"]["news"] is None
    assert len(payload["diagnostics"]["selected_indicators"]) >= 6
    assert payload["diagnostics"]["news_summary"]["count"] >= 1
    assert payload["diagnostics"]["benchmark_code"] == case["expected_benchmark"]

    expected_indicator = case.get("expected_indicator")
    if expected_indicator:
        assert expected_indicator in payload["diagnostics"]["selected_indicators"]

    if expected_engine:
        assert payload["diagnostics"]["analysis_engine"] == expected_engine
    if expected_engine == "llm_mcp":
        assert payload["diagnostics"]["llm_model"] == expected_model
        assert payload["diagnostics"]["tool_trace"]
        assert payload["diagnostics"]["llm_response_id"]
        assert payload["diagnostics"]["local_report_dir"]
        assert payload["diagnostics"]["local_report_files"]


@pytest.mark.parametrize("case", REAL_DATA_CASES, ids=[case["case_id"] for case in REAL_DATA_CASES])
async def test_real_data_analyze_cases(real_client, case: dict) -> None:
    """The app should produce a complete live analysis across diverse symbols."""
    started = perf_counter()
    response = await real_client.post(
        "/analyze",
        json={
            "symbol": case["symbol"],
            "stock_period": "3mo",
            "indicator_period": "6mo",
            "news_days": 14,
            "max_news_results": 5,
        },
    )
    elapsed_seconds = round(perf_counter() - started, 3)

    artifact_payload = {
        "case_id": case["case_id"],
        "symbol": case["symbol"],
        "elapsed_seconds": elapsed_seconds,
        "status_code": response.status_code,
    }

    if response.headers.get("content-type", "").startswith("application/json"):
        artifact_payload["response"] = response.json()
    else:
        artifact_payload["response_text"] = response.text

    _save_case_artifact(case["case_id"], artifact_payload)

    assert response.status_code == 200, response.text
    await _assert_analysis_payload(response.json(), case)
