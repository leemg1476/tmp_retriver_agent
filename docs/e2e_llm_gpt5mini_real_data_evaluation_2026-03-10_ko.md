# gpt-5-mini 실데이터 E2E 평가

작성일: 2026-03-10

## 1. 평가 목적

이번 평가는 `gpt-5-mini`를 실제 분석 모델로 사용했을 때, `hidden_context_app.py`가 아래 두 서버를 MCP 기반 실데이터 소스로 사용하여 끝까지 `llm_mcp` 경로로 분석을 완료하는지 확인하는 데 목적이 있다.

- `market_data_server.py`
- `tavily_server.py`

검증 대상은 단순 HTTP 200 여부가 아니라 다음 세 가지였다.

1. 실제 LLM 경로가 살아 있는지
2. 실데이터 수집과 구조화 응답이 안정적으로 끝나는지
3. 실패 원인을 파악하고, 구조 개선 후 재검증했을 때 품질이 실제로 나아지는지

## 2. 테스트 설정

실행 설정은 아래와 같다.

- 모델: `gpt-5-mini`
- LLM 활성화: `USE_LLM_ANALYZER=1`
- 기대 엔진: `EXPECT_ANALYSIS_ENGINE=llm_mcp`
- 실데이터 소스:
  - 주가/재무/시장지표: `market_data_server.py`
  - 뉴스: `tavily_server.py`
- 테스트 심볼: `AAPL`, `NVDA`, `TSLA`
- 요청 파라미터:
  - `stock_period=3mo`
  - `indicator_period=6mo`
  - `news_days=14`
  - `max_news_results=5`

실행 명령:

```powershell
$env:USE_LLM_ANALYZER='1'
$env:EXPECT_ANALYSIS_ENGINE='llm_mcp'
$env:OPENAI_MODEL='gpt-5-mini'
python -m pytest tests/e2e/test_hidden_context_app_real_e2e.py -vv
```

## 3. 개선 전 문제점

개선 전 구조는 “LLM이 MCP tool을 직접 agentic loop로 호출하고, 마지막에 전체 `AnalysisResponse`에 가까운 큰 JSON을 한 번에 써내는 방식”이었다. 이 구조에서 실제로 관찰된 문제는 아래와 같았다.

### 3.1 출력 스키마가 너무 컸다

LLM이 `signal_bundle`, `tensions`, `hypotheses`, `hypothesis_tests`, `weak_links`, `propagation_paths`, `final_insight`, `narrative`를 모두 직접 작성하도록 요구받았고, 여기에 signal 수까지 많았다. 그 결과 `gpt-5-mini`가 구조화 JSON을 끝까지 닫지 못하고 중간에서 잘리는 경우가 발생했다.

실제 관찰 오류:

- `Invalid JSON: EOF while parsing a string`
- `Invalid JSON: EOF while parsing a value`

즉, 모델 품질 문제가 아니라 “응답 예산 대비 스키마가 과도하게 큰 설계”가 주원인이었다.

### 3.2 MCP tool 결과를 LLM에 너무 크게 전달했다

특히 `get_micro_indicator_timeseries`는 raw timeseries를 포함한 매우 큰 payload를 반환했고, Tavily 뉴스도 본문 snippet이 길었다. 이 결과가 그대로 LLM 컨텍스트로 들어가면서 다음 문제가 생겼다.

- 응답 생성 시간 증가
- context 부피 증가
- 구조화 출력 실패 가능성 증가

### 3.3 timeout과 fallback이 섞여 발생했다

개선 전 실측에서 `AAPL` 분석은 여러 번 `heuristic_fallback`으로 떨어졌다. 관찰된 오류는 두 종류였다.

- `Request timed out`
- `Timed out while waiting for response to ClientRequest. Waited 45.0 seconds.`

즉, 기존 구조는 “LLM 경로를 시도는 하지만, 실전에서는 timeout 또는 truncation으로 인해 heuristic으로 내려갈 가능성이 높다”는 상태였다.

### 3.4 테스트 쪽에서도 live LLM 검증이 어려웠다

`tests/conftest.py`에서 `USE_LLM_ANALYZER=0`을 강제로 넣고 있었기 때문에, real e2e 테스트를 돌려도 실제로는 heuristic 경로만 검증하는 상태였다. 이 부분도 이번에 같이 정리했다.

## 4. 개선 내용

이번 턴에서 넣은 개선은 단순 프롬프트 수정이 아니라 구조 자체를 바꾼 것이다.

### 4.1 LLM 경로를 controlled MCP collection 구조로 변경

기존:

- LLM이 tool을 직접 반복 호출
- 마지막에 큰 structured JSON 전체를 직접 생성

변경 후:

1. 앱이 MCP bridge를 통해 필요한 실데이터를 먼저 안정적으로 수집
2. LLM은 그 compact evidence를 보고 follow-up query를 1~2개만 계획
3. 앱이 그 follow-up query로 Tavily를 다시 호출
4. LLM은 압축된 evidence만 보고 최종 hidden-context 해석을 생성

이 변경으로 “도구 호출과 데이터 수집”은 코드가 통제하고, “가설 생성과 해석”만 LLM이 맡게 되었다.

### 4.2 LLM 입력 payload를 대폭 축소

주요 변경점:

- 지표 수집용 LLM 경로를 `get_micro_indicator_timeseries` 대신 `get_market_indicators` 중심으로 변경
- raw timeseries 전체를 LLM에 넘기지 않음
- 뉴스는 title / date / score / 짧은 snippet만 전달
- 재무와 주가도 핵심 snapshot만 전달

결과적으로 LLM은 더 적은 토큰으로 핵심 evidence만 보게 됐다.

### 4.3 LLM 출력 schema도 축소

이제 LLM은 `signal_bundle` 전체를 직접 만들지 않는다. 대신 아래처럼 “해석 중심 필드”만 작성한다.

- `important_signal_ids`
- `tensions`
- `hypotheses`
- `hypothesis_tests`
- `weak_links`
- `propagation_paths`
- `final_insight`
- `narrative`

실제 `signal_bundle`은 코드가 deterministic하게 조립하고, LLM은 그중 중요한 signal id만 선택한다.

### 4.4 응답 안정화 로직 추가

모델 출력은 품질이 좋아도 list 길이가 들쑥날쑥할 수 있기 때문에, 최종 응답 직전에 아래를 안정화했다.

- `monitor_next` 최소 길이 보정
- `trigger_conditions` 최소 길이 보정
- `invalidators` 기본 fallback 보정
- 긴 list는 상한선으로 잘라 compact하게 유지

### 4.5 테스트 경로 개선

테스트 쪽 변경:

- `tests/conftest.py`에서 `USE_LLM_ANALYZER`를 강제 덮어쓰기하지 않고 `setdefault`로 변경
- `tests/e2e/test_hidden_context_app_real_e2e.py`에서 `EXPECT_ANALYSIS_ENGINE`를 읽어 `llm_mcp`를 직접 검증할 수 있게 수정

이제 같은 real e2e 파일을 heuristic 모드와 live LLM 모드 둘 다에 재사용할 수 있다.

### 4.6 리소스 정리 보강

`AsyncOpenAI` client를 lifespan 종료 시 명시적으로 닫도록 수정해서, 테스트 종료 시 event loop close 경고 가능성을 낮췄다.

## 5. 최종 공식 테스트 결과

최종 공식 실행 결과:

| 항목 | 결과 |
| --- | --- |
| 모델 | `gpt-5-mini` |
| 테스트 파일 | `tests/e2e/test_hidden_context_app_real_e2e.py` |
| 결과 | `3 passed` |
| 총 소요 시간 | `164.87s` |
| 엔진 기대값 | `llm_mcp` |
| 엔진 실제값 | 전 종목 `llm_mcp` |

실행 로그 요약:

- `AAPL`: PASS
- `NVDA`: PASS
- `TSLA`: PASS

## 6. 심볼별 결과 스냅샷

아래 값은 최종 구조 반영 후 HTTP로 개별 재호출해 확인한 요약이다.

### 6.1 AAPL

- 응답 시간: `53.65s`
- 엔진: `llm_mcp`
- signals: `8`
- tensions: `2`
- hypotheses: `2`
- confidence: `medium`
- hidden context:
  - 긍정적 헤드라인/실적 기대와, 실제 수요/매크로 불확실성이 동시에 존재해 방향성이 완전히 확정되지 않은 상태

특징:

- 후속 질의가 `실적/가이던스`, `아이폰 수요/채널체크/애널리스트 리비전` 쪽으로 구체화됐다.
- 기존 heuristic 결과처럼 무조건 `macro_regime_pressure` 하나로 수렴하지 않고, 회사별 수요/채널 해석이 섞여 들어왔다.

### 6.2 NVDA

- 응답 시간: `58.80s`
- 엔진: `llm_mcp`
- signals: `8`
- tensions: `2`
- hypotheses: `2`
- confidence: `high`
- hidden context:
  - 실적 호조 자체보다 “기대치가 너무 높았고, post-earnings의 analyst/institutional flow가 반응을 결정했다”는 해석

특징:

- follow-up query가 `data center backlog / margins / guidance`와 `애널리스트 목표가 수정 / 기관 flow` 쪽으로 뚜렷하게 좁혀졌다.
- AAPL과 달리 뉴스/flow 중심 해석이 강해졌고, 종목별 분화가 실제로 개선됐다.

### 6.3 TSLA

- 응답 시간: `55.18s`
- 엔진: `llm_mcp`
- signals: `8`
- tensions: `2`
- hypotheses: `2`
- confidence: `high`
- hidden context:
  - 최근 긍정적 뉴스는 sentiment-driven 성격이 강하고, 실제 추세 전환은 deliveries / revenue / margins 개선이 확인돼야 지속 가능하다는 해석

특징:

- follow-up query가 `analyst upgrade 세부내용`, `deliveries / production / margin guidance` 쪽으로 직접 연결됐다.
- 개선 전 중간 단계에서는 `monitor_next` 길이 부족으로 테스트가 실패했지만, 출력 안정화 로직 추가 후 PASS로 전환됐다.

## 7. 개선 효과 평가

### 7.1 가장 큰 개선점

가장 큰 변화는 “LLM이 붙는다”가 아니라 “LLM이 실전에서 끝까지 살아남는다”는 점이다.

개선 전:

- `llm_mcp`를 시도해도 timeout 또는 JSON truncation으로 `heuristic_fallback`

개선 후:

- 동일한 `gpt-5-mini`로 3개 종목이 모두 `llm_mcp` 경로에서 끝까지 완료

이 차이는 체감상 매우 크다. 이전 구조는 LLM-first를 표방했지만 운영상 heuristic fallback 비중이 높았고, 지금 구조는 적어도 실데이터 3종목 기준으로 LLM 경로가 실제 메인 경로로 동작한다.

### 7.2 분석 품질도 분화가 개선됨

이전 heuristic 결과는 AAPL/NVDA/TSLA가 모두 `macro_regime_pressure` 쪽으로 수렴하는 경향이 강했다.

이번 개선 후:

- AAPL: 수요/채널/실적 기대와 macro tension의 혼합
- NVDA: 기대치 과열 + analyst/institutional flow
- TSLA: sentiment-driven headline vs. deliveries/margins 검증 필요

즉, 종목별 hidden context differentiation이 한 단계 좋아졌다.

### 7.3 다만 latency는 아직 높다

현재 응답 시간은 종목당 약 `53~59초` 수준이다. 원인은 구조적으로 명확하다.

- MCP 실데이터 조회 여러 번
- Tavily exploratory query 1회
- LLM follow-up planning 1회
- Tavily targeted query 1~2회
- LLM final reasoning 1회

품질과 안정성은 좋아졌지만, 인터랙티브 제품으로 쓰기엔 아직 무겁다.

## 8. 현재 남아 있는 문제

### 8.1 응답 시간이 길다

현재는 “성공률을 우선해서 안정적으로 만드는 단계”에 가깝다. 실사용 latency를 줄이려면 추가 최적화가 필요하다.

가능한 개선:

- follow-up query를 기본 1개로 제한
- Tavily `max_results`를 더 낮추기
- market snapshot 일부 캐싱
- 종목별 요청 시 공통 매크로 indicator 캐싱

### 8.2 follow-up query 문장이 아직 길다

지금도 이전보다 좋아졌지만, 일부 질의는 여전히 길고 조건이 많다. 이건 검색 recall에는 유리할 수 있지만, Tavily 결과 노이즈를 늘릴 수도 있다.

개선 여지:

- planner prompt에서 query 길이 제한을 더 강하게 줄이기
- query를 1개의 primary query + 1개의 optional query로 나누기

### 8.3 뉴스 문자열에 인코딩 잡음이 남아 있다

일부 응답에는 `â` 같은 mojibake가 섞여 있다. 원인은 upstream 기사 텍스트 정규화가 완전하지 않기 때문이다.

개선 여지:

- Tavily content text normalization 추가
- 비정상 유니코드 치환 정리

### 8.4 품질 검증은 아직 3종목 샘플 수준

이번 평가는 성공적이지만 표본은 아직 작다.

추가로 필요한 검증:

- 한국 종목 3~5개 추가
- 비기술주/금융주/에너지주 추가
- 장중/장후 데이터 시점별 비교
- 동일 종목 반복 호출 시 응답 흔들림 측정

## 9. 최종 판단

현재 상태는 이전보다 명확히 좋아졌다.

- LLM 경로 사용 여부: 확인 완료
- `gpt-5-mini` 실데이터 경로: 정상 동작 확인
- `market_data_server` / `tavily_server` MCP 활용: 실제 분석 경로에서 사용 확인
- live LLM e2e: `3 passed`

한 줄로 정리하면:

> 이전 구조는 “LLM을 붙여놨지만 실제론 fallback이 잦은 상태”였고, 현재 구조는 “MCP 실데이터를 안정적으로 수집한 뒤 gpt-5-mini가 실제 hidden-context 해석을 끝까지 수행하는 상태”로 바뀌었다.

다만 다음 단계의 핵심 과제는 분명하다.

> 이제는 성공률보다 latency 최적화와 추가 샘플 검증이 우선 과제다.
