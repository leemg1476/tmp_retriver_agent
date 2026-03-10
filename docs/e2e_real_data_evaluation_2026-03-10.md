# Real-Data E2E Evaluation

> Updated Korean live-LLM evaluation for `gpt-5-mini`:
> `docs/e2e_llm_gpt5mini_real_data_evaluation_2026-03-10_ko.md`

Date: 2026-03-10

## Scope

- Target app: `hidden_context_app.py`
- Downstream services: `market_data_server.py`, `tavily_server.py`
- Data mode: real market data + real indicator data + real news data
- Endpoint under test: `POST /analyze`
- Symbols used: `AAPL`, `NVDA`, `TSLA`

## Execution Method

1. Started local downstream servers on `http://127.0.0.1:8001` and `http://127.0.0.1:8003`
2. Started `hidden_context_app.py` on `http://127.0.0.1:8000`
3. Executed:

```bash
pytest tests/e2e/test_hidden_context_app_real_e2e.py -vv
```

4. Repeated the same real-data e2e suite 3 times

## Official Run Results

| Run | Exit Code | Stopwatch Time (s) | Pytest Result |
| --- | --- | ---: | --- |
| 1 | 0 | 16.77 | `3 passed in 15.29s` |
| 2 | 0 | 16.11 | `3 passed in 14.71s` |
| 3 | 0 | 16.55 | `3 passed in 15.09s` |

## Test Coverage

- `test_real_data_analyze_aapl`
- `test_real_data_analyze_nvda`
- `test_real_data_analyze_tsla`

Each test verified:

- `/analyze` returns HTTP 200
- `signal_bundle`, `tensions`, `hypotheses`, `final_insight`, `diagnostics` are all populated
- no top-level downstream error was reported for stock price, stock timeseries, indicator retrieval, or news retrieval
- a non-empty hidden-context explanation was generated from real data

## Observed Live Output Snapshot

| Symbol | Confidence | Hidden Context | Signals | Tensions | Hypothesis Status | News Count | Indicator Count |
| --- | --- | --- | ---: | --- | --- | ---: | ---: |
| AAPL | medium | macro risk regime | 19 | `volatility_stress` | `macro_regime_pressure:supported` | 5 | 12 |
| NVDA | low | macro risk regime | 20 | `volatility_stress` | `macro_regime_pressure:unresolved` | 5 | 13 |
| TSLA | low | macro risk regime | 19 | `volatility_stress` | `macro_regime_pressure:weak` | 5 | 12 |

## Evaluation

### 1. Stability

The suite was stable across all 3 official runs. There were no intermittent HTTP failures, no schema regressions, and no dependency-availability failures. From an operational perspective, the app can complete the full end-to-end path repeatedly against live data.

### 2. Functional Completeness

The end-to-end path worked as intended:

- stock price and stock timeseries were fetched successfully
- indicator bundles from `indicator_list.py` were selected and retrieved successfully
- Tavily news retrieval returned usable news items
- the orchestrator built structured output all the way through `final_insight`

This means the project is functionally wired correctly for live usage.

### 3. Insight Quality

This is where the main limitation showed up.

All 3 live analyses converged on the same broad hidden-context family: `macro_regime_pressure`. In all three cases, the dominant detected tension was only `volatility_stress`. That indicates the current heuristic stack is operational, but it is biased toward a macro-volatility explanation when VIX is elevated.

What this means in practice:

- the pipeline is producing complete outputs
- the outputs are not yet sufficiently discriminative across different stocks
- stock-specific and news-specific variation is not strong enough to override the macro-volatility branch

In other words, the system is passing e2e from a systems perspective, but the reasoning layer is still somewhat coarse from an analysis-quality perspective.

### 4. Confidence Calibration

The confidence results were directionally sensible:

- AAPL received `medium` because the macro hypothesis was actually supported by targeted retrieval
- NVDA and TSLA remained `low` because targeted evidence did not strongly confirm the same macro interpretation

This is a positive sign. The confidence layer is not blindly overclaiming even when the hidden-context family collapses to a similar explanation.

### 5. Main Weaknesses Found

1. The tension detector appears too sensitive to volatility regime signals, especially VIX.
2. Real-news differentiation is not yet strong enough to generate clearly different hypothesis families across AAPL, NVDA, and TSLA.
3. Because only one main tension dominated in live runs, the output risks becoming a repeated macro narrative rather than a truly stock-specific hidden-context discovery engine.

### 6. Recommended Next Improvements

1. Reduce the weight of `volatility_stress` unless it is confirmed by multiple cross-asset tensions such as credit spread widening, benchmark-relative divergence, or FX stress.
2. Strengthen company-specific news parsing so that earnings, guidance, product, legal, and analyst actions can dominate the hypothesis ranking when appropriate.
3. Add real-data evaluation cases that explicitly compare cross-symbol differentiation, not only response completeness.
4. Add persistence of raw retrieved news/article metadata for later audit of why a hypothesis was chosen.

## Bottom-Line Assessment

System reliability: good

- The app passed 3 consecutive real-data e2e runs without instability.

Analysis quality: moderate

- The system returns complete structured insight, but the live results are still too concentrated around a macro-volatility explanation.

Production-readiness for live experimentation: acceptable

- Good enough to continue iterative development and manual evaluation.
- Not yet strong enough to claim robust hidden-context differentiation across stocks.

## Artifacts

- `.codex-test-logs/real-e2e-run1.log`
- `.codex-test-logs/real-e2e-run2.log`
- `.codex-test-logs/real-e2e-run3.log`
- `.codex-test-logs/market.stderr.log`
- `.codex-test-logs/tavily.stderr.log`
- `.codex-test-logs/app.stderr.log`
