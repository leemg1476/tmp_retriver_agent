# Hidden Context Discovery Agent

`init.md`의 아키텍처를 실제 실행 가능한 형태로 옮긴 프로젝트입니다. 기본 분석 경로는 이제 `LLM-first`입니다.

- `market_data_server.py`와 `tavily_server.py`는 `/mcp` 엔드포인트를 가진 HTTP MCP 서버로 실행됩니다.
- `hidden_context_app.py`는 두 MCP 서버를 로컬 MCP client로 연결하고, 그 tool들을 OpenAI Responses tool-calling에 연결합니다.
- `OPENAI_API_KEY`가 없거나 LLM/MCP 경로가 실패하면 기존 heuristic 파이프라인으로 fallback 합니다.

분석 순서는 아래와 같습니다.

1. Surface signal collection
2. Tension / anomaly detection
3. Hidden-context hypothesis generation
4. Hypothesis-driven retrieval
5. Weak link / propagation mapping
6. User-facing structural insight

## Components

- `market_data_server.py`: 주가, 재무, 지표, 지표 시계열 MCP-style 서버
- `tavily_server.py`: Tavily 검색 MCP-style 서버
- `hidden_context_app.py`: 위 두 MCP 서버를 LLM tool-calling에 연결해 hidden-context 분석을 수행하는 FastAPI 앱
- `src/context_agent/pipeline.py`: stage별 분석 파이프라인
- `src/context_agent/models.py`: `init.md`의 structured contract를 반영한 스키마
- `src/context_agent/llm_analyzer.py`: OpenAI Responses + MCP tool bridge 기반 LLM analyzer
- `src/context_agent/mcp_bridge.py`: local MCP client bridge

## Local run

```bash
pip install -r requirements.txt
python market_data_server.py
python tavily_server.py
python hidden_context_app.py
```

`hidden_context_app.py`는 로컬 실행 시 `http://127.0.0.1:8001`, `http://127.0.0.1:8003`를 기본 downstream 주소로 사용합니다.

LLM 경로를 사용하려면 `.env.dev`에 유효한 `OPENAI_API_KEY`가 있어야 합니다.

추가 환경변수:

- `USE_LLM_ANALYZER=1|0`
- `OPENAI_MODEL=gpt-5-mini`
- `OPENAI_REQUEST_TIMEOUT_SECONDS=90`
- `OPENAI_MAX_OUTPUT_TOKENS=5000`
- `OPENAI_REASONING_EFFORT=low`
- `SAVE_ANALYSIS_REPORTS=1|0`
- `ANALYSIS_REPORT_DIR=artifacts/analysis_reports`

## Docker run

```bash
docker compose up --build
```

## API

### Health

```bash
curl http://localhost:8000/health
```

`/health` 응답에는 현재 선호 엔진(`llm_mcp` 또는 `heuristic`), LLM 설정 여부, MCP startup 상태도 포함됩니다.

### Indicator catalog

```bash
curl http://localhost:8000/indicators
```

### Analyze

```bash
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "AAPL",
    "stock_period": "3mo",
    "indicator_period": "6mo",
    "news_days": 14,
    "max_news_results": 6
  }'
```

응답에는 다음이 포함됩니다.

- `signal_bundle`
- `tensions`
- `hypotheses`
- `hypothesis_tests`
- `weak_links`
- `propagation_paths`
- `final_insight`
- `narrative`
- `report_text`

LLM 경로가 활성화되어 있으면 분석마다 로컬 UTF-8 아티팩트도 저장됩니다.

- 기본 경로: `artifacts/analysis_reports/<YYYY-MM-DD>/<analysis_id>/`
- 주요 파일: `analysis_response.json`, `analysis_report.md`, `final_llm_response_raw.json`

## Notes

- 기본 종목 벤치마크는 미국 종목이면 `S&P500` 또는 `NASDAQ/SOX`, 한국 종목이면 `KOSPI`입니다.
- `market_data_server.py`에 `get_stock_timeseries` 툴을 추가해 종목 상대 강도와 volume shock을 계산할 수 있게 했습니다.
- 현재 구조는 `LLM-first / heuristic-fallback`입니다.
- OpenAI의 remote MCP는 외부에서 접근 가능한 `server_url`이 필요하므로, 이 프로젝트에서는 로컬 MCP client bridge를 사용해 same-machine MCP tool을 LLM에 연결했습니다.
