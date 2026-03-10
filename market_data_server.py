"""MCP Server for Market Data"""

import math
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import pandas as pd
import requests
import yfinance as yf
from fastmcp import FastMCP

# Load environment configuration (auto-loads on import)
import src.utils.env_loader  # noqa: F401   # pylint: disable=unused-import
from src.utils.indicator_list import (
    BOK_INDICATORS,
    BOK_YOY_INDICATORS,
    FRED_INDICATORS,
    FRED_YOY_INDICATORS,
    YFINANCE_INDICATORS,
)

# FRED API 키 (https://fred.stlouisfed.org/api/api_key.html 에서 발급)
FRED_API_KEY = os.getenv("FRED_API_KEY", None)
ALPHA_API_KEY = os.getenv("ALPHA_API_KEY", None)
BOK_API_KEY = os.getenv("BOK_API_KEY", None)

# Initialize MCP server
mcp = FastMCP("Market Data Server")


def __get_indicator_data(
    indicator: str,
    period: str = "1mo",
    start_date: str | None = None,
    end_date: str | None = None,
    latest_only: bool = False,
) -> tuple[pd.DataFrame, dict | None, str | None]:
    """Fetch indicator data and return (dataframe, metadata, error)."""
    if indicator in YFINANCE_INDICATORS:
        symbol, description = YFINANCE_INDICATORS[indicator]
        effective_period = "5d" if latest_only else period
        df = fetch_yfinance_timeseries(symbol, period=effective_period)
        metadata = {
            "frequency": "daily",
            "source": "yfinance",
            "description": description,
        }
        if df.empty:
            return df, metadata, "No data returned from yfinance"
        return df, metadata, None
    if indicator in FRED_INDICATORS:
        series_id, description, frequency = FRED_INDICATORS[indicator]
        if latest_only and start_date is None and end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")
            start_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        df = fetch_fred_timeseries(series_id, start_date, end_date)
        metadata = {
            "frequency": frequency,
            "source": "FRED",
            "description": description,
            "note": "forward-filled to daily" if frequency != "daily" else None,
        }
        if df.empty:
            return df, metadata, "No data returned from FRED"
        return df, metadata, None
    if indicator in FRED_YOY_INDICATORS:
        series_id, description, frequency = FRED_YOY_INDICATORS[indicator]
        if latest_only and start_date is None and end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")
            start_date = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d")
        df_level = fetch_fred_timeseries(series_id, start_date, end_date)
        if df_level.empty:
            metadata = {
                "frequency": frequency,
                "source": "FRED",
                "description": description,
                "calculation": "Year-over-Year percentage change",
                "note": "forward-filled to daily" if frequency != "daily" else None,
            }
            return df_level, metadata, "No data returned from FRED for YoY calculation"
        df_yoy = df_level.pct_change(periods=12) * 100
        df_yoy.columns = [indicator]
        metadata = {
            "frequency": frequency,
            "source": "FRED",
            "description": description,
            "calculation": "Year-over-Year percentage change",
            "note": "forward-filled to daily" if frequency != "daily" else None,
        }
        if df_yoy.empty:
            return df_yoy, metadata, "No YoY data after calculation"
        return df_yoy, metadata, None
    if indicator in BOK_INDICATORS:
        series_spec, description, frequency = BOK_INDICATORS[indicator]
        if "|" in series_spec:
            df = fetch_bok_timeseries(series_spec, start_date, end_date)
            source_name = "BOK_ECOS"
        else:
            df = fetch_fred_timeseries(series_spec, start_date, end_date)
            source_name = "FRED"
        metadata = {
            "frequency": frequency,
            "source": source_name,
            "description": description,
        }
        if df.empty:
            return df, metadata, "No data returned from BOK indicator source"
        return df, metadata, None
    if indicator in BOK_YOY_INDICATORS:
        series_id, description, frequency = BOK_YOY_INDICATORS[indicator]
        df_level = fetch_fred_timeseries(series_id, start_date, end_date)
        if df_level.empty:
            metadata = {
                "frequency": frequency,
                "source": "FRED",
                "description": description,
                "calculation": "Year-over-Year percentage change",
            }
            return df_level, metadata, "No data returned from source for YoY calculation"
        yoy_periods = 4 if frequency == "quarterly" else 12
        df_yoy = df_level.pct_change(periods=yoy_periods) * 100
        df_yoy.columns = [indicator]
        metadata = {
            "frequency": frequency,
            "source": "FRED",
            "description": description,
            "calculation": "Year-over-Year percentage change",
        }
        if df_yoy.empty:
            return df_yoy, metadata, "No YoY data after calculation"
        return df_yoy, metadata, None
    if indicator == "yield_curve":
        effective_period = "5d" if latest_only else period
        df_10y = fetch_yfinance_timeseries("^TNX", period=effective_period)
        df_2y = fetch_yfinance_timeseries("^IRX", period=effective_period)
        metadata = {
            "frequency": "daily",
            "source": "yfinance",
            "description": "Yield curve spread (10Y - 2Y)",
        }
        if df_10y.empty or df_2y.empty:
            return pd.DataFrame(), metadata, "Failed to fetch yield curve components"
        df_combined = pd.DataFrame(index=df_10y.index.union(df_2y.index))
        df_combined["treasury_10y"] = df_10y.iloc[:, 0]
        df_combined["treasury_2y"] = df_2y.iloc[:, 0] * (10 / 3)
        df_combined = df_combined.ffill().dropna()
        df_combined["spread"] = df_combined["treasury_10y"] - df_combined["treasury_2y"]
        df_spread = df_combined[["spread"]]
        if df_spread.empty:
            return df_spread, metadata, "Yield curve spread is empty"
        return df_spread, metadata, None
    return pd.DataFrame(), None, "unknown indicator"


def _to_float_or_none(value: Any) -> float | None:
    """Safely convert value to float."""
    try:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return None
        out = float(value)
        if math.isfinite(out):
            return out
        return None
    except Exception:
        return None


def _safe_pct_change(latest: float | None, previous: float | None) -> float | None:
    """Return percentage change if possible."""
    if latest is None or previous is None or previous == 0:
        return None
    return ((latest - previous) / previous) * 100


def _normalize_equity_symbol(symbol: str) -> str:
    """Normalize US/KR ticker input for yfinance."""
    cleaned = symbol.strip().upper()
    if cleaned.isdigit() and len(cleaned) == 6:
        return f"{cleaned}.KS"
    return cleaned


def _infer_unit_hint(indicator: str, metadata: dict | None) -> str | None:
    """Best-effort unit hint to help LLM interpret raw values."""
    if indicator.startswith("usd_") or indicator.endswith("_usd"):
        return "exchange_rate"
    if "yield" in indicator or "rate" in indicator or indicator.startswith("treasury_"):
        return "percent"
    if "yoy" in indicator:
        return "percent_yoy"
    if indicator in {"vix", "vix9d", "vvix", "vxn"}:
        return "index_points"
    if metadata and metadata.get("source") == "FRED":
        return "fred_series_units"
    if "index" in indicator or indicator == "yield_curve_spread":
        return "index_points"
    return None


def _build_snapshot_metrics(
    indicator: str, series: pd.Series, metadata: dict | None
) -> dict[str, Any]:
    """Create a richer snapshot payload from recent series points."""
    clean_series = series.dropna()
    if clean_series.empty:
        return {"error": "no_valid_values"}

    latest = _to_float_or_none(clean_series.iloc[-1])
    previous = _to_float_or_none(clean_series.iloc[-2]) if len(clean_series) > 1 else None
    first = _to_float_or_none(clean_series.iloc[0])
    min_value = _to_float_or_none(clean_series.min())
    max_value = _to_float_or_none(clean_series.max())

    position_in_window_pct = None
    if (
        latest is not None
        and min_value is not None
        and max_value is not None
        and max_value != min_value
    ):
        position_in_window_pct = ((latest - min_value) / (max_value - min_value)) * 100

    latest_idx = clean_series.index[-1]
    latest_date = pd.to_datetime(latest_idx).strftime("%Y-%m-%d")
    staleness_days = (datetime.now(timezone.utc).date() - pd.to_datetime(latest_idx).date()).days

    payload: dict[str, Any] = {
        "value": latest,
        "previous_value": previous,
        "change": None if latest is None or previous is None else latest - previous,
        "change_pct": _safe_pct_change(latest, previous),
        "window_change_pct": _safe_pct_change(latest, first),
        "window_min": min_value,
        "window_max": max_value,
        "position_in_window_pct": position_in_window_pct,
        "lookback_points": int(len(clean_series)),
        "as_of": latest_date,
        "staleness_days": int(staleness_days),
        "unit_hint": _infer_unit_hint(indicator, metadata),
    }

    if metadata:
        payload["source"] = metadata.get("source")
        payload["frequency"] = metadata.get("frequency")
        payload["description"] = metadata.get("description")
        if metadata.get("calculation"):
            payload["calculation"] = metadata.get("calculation")

    return payload


@mcp.tool(
    name="get_stock_price",
    description="주어진 심볼의 현재 주식 가격, 변동폭, 변동률을 조회합니다.",
)
async def get_stock_price(symbol: str) -> Dict[str, Any]:
    """
    Get current stock price for a given symbol

    Args:
        symbol: Stock ticker symbol (e.g., 'AAPL', 'GOOGL')

    Returns:
        Dictionary with current price, change, and timestamp
    """
    try:
        normalized_symbol = _normalize_equity_symbol(symbol)
        ticker = yf.Ticker(normalized_symbol)
        info = ticker.info
        hist = ticker.history(period="2d")

        if hist.empty:
            raise ValueError(f"No data found for symbol {symbol}")

        current_price = hist["Close"].iloc[-1]

        # Calculate change from previous close
        if len(hist) > 1:
            prev_close = hist["Close"].iloc[-2]
            change = current_price - prev_close
            change_percent = (change / prev_close) * 100
        else:
            change = 0
            change_percent = 0

        return {
            "symbol": normalized_symbol,
            "price": round(float(current_price), 2),
            "change": round(float(change), 2),
            "change_percent": round(float(change_percent), 2),
            "timestamp": datetime.now().isoformat(),
            "currency": info.get("currency", "USD"),
        }
    except Exception as e:
        return {
            "symbol": _normalize_equity_symbol(symbol),
            "error": str(e),
            "timestamp": datetime.now().isoformat(),
        }


@mcp.tool(
    name="get_stock_timeseries",
    description="Return stock price and volume timeseries with derived snapshot metrics for a symbol.",
)
async def get_stock_timeseries(
    symbol: str,
    period: str = "3mo",
    interval: str = "1d",
) -> Dict[str, Any]:
    """Return stock close/volume series plus short-horizon momentum metrics."""
    valid_periods = {"5d", "1mo", "3mo", "6mo", "1y", "2y", "5y"}
    valid_intervals = {"1d", "1wk"}
    normalized_symbol = _normalize_equity_symbol(symbol)

    if period not in valid_periods:
        return {
            "symbol": normalized_symbol,
            "error": f"Invalid period. Use one of: {', '.join(sorted(valid_periods))}",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    if interval not in valid_intervals:
        return {
            "symbol": normalized_symbol,
            "error": f"Invalid interval. Use one of: {', '.join(sorted(valid_intervals))}",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    try:
        ticker = yf.Ticker(normalized_symbol)
        hist = ticker.history(period=period, interval=interval, auto_adjust=False)

        if hist.empty:
            raise ValueError(f"No time-series data found for symbol {normalized_symbol}")

        hist = hist.copy()
        hist_index = pd.to_datetime(hist.index)
        if getattr(hist_index, "tz", None) is not None:
            hist_index = hist_index.tz_localize(None)
        hist.index = hist_index
        hist = hist.sort_index()

        close_series = hist["Close"].dropna()
        volume_series = hist["Volume"].dropna() if "Volume" in hist else pd.Series(dtype=float)

        latest_close = _to_float_or_none(close_series.iloc[-1]) if not close_series.empty else None
        prev_close = _to_float_or_none(close_series.iloc[-2]) if len(close_series) > 1 else None

        def pct_from_lookback(lookback: int) -> float | None:
            if len(close_series) <= lookback:
                return None
            latest_value = _to_float_or_none(close_series.iloc[-1])
            prior_value = _to_float_or_none(close_series.iloc[-(lookback + 1)])
            return _safe_pct_change(latest_value, prior_value)

        avg_volume_20 = (
            _to_float_or_none(volume_series.tail(20).mean()) if not volume_series.empty else None
        )
        latest_volume = _to_float_or_none(volume_series.iloc[-1]) if not volume_series.empty else None
        volume_ratio_20d = None
        if latest_volume is not None and avg_volume_20 not in (None, 0):
            volume_ratio_20d = latest_volume / avg_volume_20

        info = ticker.info
        latest_idx = close_series.index[-1]

        return {
            "symbol": normalized_symbol,
            "period": period,
            "interval": interval,
            "currency": info.get("currency", "USD"),
            "snapshot": {
                "latest_close": latest_close,
                "previous_close": prev_close,
                "change": None if latest_close is None or prev_close is None else latest_close - prev_close,
                "change_percent": _safe_pct_change(latest_close, prev_close),
                "return_5d": pct_from_lookback(5),
                "return_20d": pct_from_lookback(20),
                "return_60d": pct_from_lookback(60),
                "latest_volume": latest_volume,
                "avg_volume_20d": avg_volume_20,
                "volume_ratio_20d": volume_ratio_20d,
                "as_of": latest_idx.strftime("%Y-%m-%d"),
                "points": int(len(close_series)),
            },
            "timeseries": {
                "close": {
                    idx.strftime("%Y-%m-%d"): _to_float_or_none(value)
                    for idx, value in close_series.items()
                },
                "volume": {
                    idx.strftime("%Y-%m-%d"): _to_float_or_none(value)
                    for idx, value in volume_series.items()
                },
            },
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
    except Exception as e:
        return {
            "symbol": normalized_symbol,
            "error": str(e),
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }


@mcp.tool(
    name="get_company_financials",
    description="기업의 재무 지표(시가총액, PER, EPS, 매출, 배당수익률 등)를 조회합니다. 한국 종목은 6자리 코드(예: 005930) 또는 .KS/.KQ 접미사 포함 가능.",
)
async def get_company_financials(symbol: str) -> Dict[str, Any]:
    """
    Get company financial metrics

    Args:
        symbol: Stock ticker symbol (US: AAPL, KR: 005930 or 005930.KS)

    Returns:
        Dictionary with key financial metrics
    """
    try:
        # 한국 종목 코드 자동 감지 (6자리 숫자 = 코스피/코스닥)
        if symbol.isdigit() and len(symbol) == 6:
            symbol = f"{symbol}.KS"  # 기본적으로 코스피로 처리

        symbol = _normalize_equity_symbol(symbol)
        ticker = yf.Ticker(symbol.upper())
        info = ticker.info

        def format_large_number(value):
            """Format large numbers to B/M format"""
            if not value or value == 0:
                return "N/A"
            if value >= 1e9:
                return f"${value / 1e9:.2f}B"
            elif value >= 1e6:
                return f"${value / 1e6:.2f}M"
            else:
                return f"${value:,.0f}"

        return {
            "symbol": symbol.upper(),
            "market_cap": format_large_number(info.get("marketCap")),
            "pe_ratio": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "eps": info.get("trailingEps"),
            "revenue": format_large_number(info.get("totalRevenue")),
            "profit_margin": (
                f"{info.get('profitMargins', 0) * 100:.2f}%" if info.get("profitMargins") else "N/A"
            ),
            "dividend_yield": (
                f"{info.get('dividendYield', 0) * 100:.2f}%" if info.get("dividendYield") else "N/A"
            ),
            "beta": info.get("beta"),
            "52_week_high": info.get("fiftyTwoWeekHigh"),
            "52_week_low": info.get("fiftyTwoWeekLow"),
            "company_name": info.get("longName", info.get("shortName")),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "last_updated": datetime.now().isoformat(),
        }
    except Exception as e:
        return {
            "symbol": symbol.upper(),
            "error": str(e),
            "last_updated": datetime.now().isoformat(),
        }


@mcp.tool(
    name="search_stocks",
    description="주식 이름이나 심볼로 주식을 검색합니다. 주요 미국 상장 종목을 대상으로 합니다.",
)
async def search_stocks(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Search for stocks by name or symbol

    Note: yfinance doesn't provide a search API, so this uses a predefined list
    of common stocks. For a full search, consider using a different API.

    Args:
        query: Search query string
        limit: Maximum number of results

    Returns:
        List of matching stocks with symbol, name, and exchange
    """
    # Predefined list of common stocks (yfinance doesn't have search API)
    all_stocks = [
        {"symbol": "AAPL", "name": "Apple Inc.", "exchange": "NASDAQ"},
        {"symbol": "GOOGL", "name": "Alphabet Inc.", "exchange": "NASDAQ"},
        {"symbol": "MSFT", "name": "Microsoft Corporation", "exchange": "NASDAQ"},
        {"symbol": "TSLA", "name": "Tesla, Inc.", "exchange": "NASDAQ"},
        {"symbol": "AMZN", "name": "Amazon.com Inc.", "exchange": "NASDAQ"},
        {"symbol": "NVDA", "name": "NVIDIA Corporation", "exchange": "NASDAQ"},
        {"symbol": "META", "name": "Meta Platforms Inc.", "exchange": "NASDAQ"},
        {"symbol": "BRK.B", "name": "Berkshire Hathaway Inc.", "exchange": "NYSE"},
        {"symbol": "JPM", "name": "JPMorgan Chase & Co.", "exchange": "NYSE"},
        {"symbol": "V", "name": "Visa Inc.", "exchange": "NYSE"},
        {"symbol": "WMT", "name": "Walmart Inc.", "exchange": "NYSE"},
        {"symbol": "JNJ", "name": "Johnson & Johnson", "exchange": "NYSE"},
        {"symbol": "PG", "name": "Procter & Gamble", "exchange": "NYSE"},
        {"symbol": "MA", "name": "Mastercard Inc.", "exchange": "NYSE"},
        {"symbol": "DIS", "name": "The Walt Disney Company", "exchange": "NYSE"},
    ]

    # Filter by query
    query_lower = query.lower()
    results = [
        stock
        for stock in all_stocks
        if query_lower in stock["symbol"].lower() or query_lower in stock["name"].lower()
    ]

    return results[:limit]


@mcp.tool(
    name="get_market_indicators",
    description="Get multiple market indicators at once. If indicators are omitted, returns all supported.",
)
async def get_market_indicators(indicators: list[str] | None = None) -> dict:
    """Return enriched snapshot values for requested market indicators."""
    if indicators is None:
        requested_indicators = (
            list(YFINANCE_INDICATORS.keys())
            + list(FRED_INDICATORS.keys())
            + list(FRED_YOY_INDICATORS.keys())
            + list(BOK_INDICATORS.keys())
            + list(BOK_YOY_INDICATORS.keys())
        )
    else:
        requested_indicators = indicators

    result: dict[str, Any] = {}
    success_count = 0

    for indicator in requested_indicators:
        try:
            df, metadata, error = __get_indicator_data(indicator, latest_only=True)
            if error:
                result[indicator] = {
                    "error": error,
                    "source": metadata.get("source") if metadata else None,
                    "frequency": metadata.get("frequency") if metadata else None,
                }
                continue
            if df.empty:
                result[indicator] = {"error": "no_data"}
                continue
            series = df.iloc[:, 0]
            snapshot = _build_snapshot_metrics(indicator, series, metadata)
            if snapshot.get("error"):
                result[indicator] = {"error": "latest_value_nan"}
                continue
            result[indicator] = snapshot
            success_count += 1
        except Exception as e:
            result[indicator] = {"error": str(e)}

    return {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "summary": {
            "requested_count": len(requested_indicators),
            "success_count": success_count,
            "failed_count": len(requested_indicators) - success_count,
        },
        "data": result,
    }


# ============================================================================
# Time-Series Helper Functions
# ============================================================================


def fetch_yfinance_timeseries(
    symbol: str, period: str = "1mo", column: str = "Close"
) -> pd.DataFrame:
    """
    yfinance에서 시계열 데이터를 조회합니다.

    Args:
        symbol: 티커 심볼 (예: "^VIX", "^TNX")
        period: 조회 기간 ("1mo", "3mo", "6mo", "1y", "2y", "5y")
        column: 반환할 컬럼 (기본값: "Close")

    Returns:
        pandas DataFrame with date index and single column
    """
    ticker = yf.Ticker(symbol)
    hist = ticker.history(period=period, interval="1d")

    if hist.empty:
        return pd.DataFrame()

    # Return only the requested column with date index
    return hist[[column]].rename(columns={column: symbol})


def fetch_fred_timeseries(
    series_id: str, start_date: str = None, end_date: str = None
) -> pd.DataFrame:
    """
    FRED API를 통해 시계열 경제 지표 데이터를 조회합니다.

    Args:
        series_id: FRED series ID (예: "UNRATE", "A191RL1Q225SBEA")
        start_date: 시작일 (YYYY-MM-DD 형식, 선택)
        end_date: 종료일 (YYYY-MM-DD 형식, 선택)

    Returns:
        pandas DataFrame with date index and value column
    """
    if not FRED_API_KEY:
        return pd.DataFrame()

    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {
        "series_id": series_id,
        "api_key": FRED_API_KEY,
        "file_type": "json",
        "sort_order": "asc",  # Changed from desc to get chronological order
    }

    if start_date:
        params["observation_start"] = start_date
    if end_date:
        params["observation_end"] = end_date

    try:
        resp = requests.get(url, params=params, timeout=10).json()

        if "observations" not in resp:
            return pd.DataFrame()

        # Parse observations into DataFrame
        data = []
        for obs in resp["observations"]:
            if obs["value"] != ".":
                data.append({"date": obs["date"], "value": float(obs["value"])})

        if not data:
            return pd.DataFrame()

        df = pd.DataFrame(data)
        df["date"] = pd.to_datetime(df["date"])
        df.set_index("date", inplace=True)
        df.columns = [series_id]

        return df
    except Exception:
        return pd.DataFrame()


def _parse_bok_time_value(time_value: str, cycle: str) -> pd.Timestamp | None:
    """Parse ECOS TIME format by cycle."""
    try:
        if cycle == "D":
            return pd.to_datetime(time_value, format="%Y%m%d")
        if cycle == "M":
            return pd.to_datetime(time_value, format="%Y%m")
        if cycle == "Q":
            if "Q" in time_value:
                year = int(time_value[:4])
                quarter = int(time_value[-1])
            else:
                year = int(time_value[:4])
                quarter = int(time_value[4:])
            month = quarter * 3
            return pd.Timestamp(year=year, month=month, day=1)
        return pd.to_datetime(time_value)
    except Exception:
        return None


def _to_bok_cycle_date(date_str: str | None, cycle: str) -> str | None:
    """Convert YYYY-MM-DD to ECOS cycle date string."""
    if not date_str:
        return None
    dt = pd.to_datetime(date_str)
    if cycle == "D":
        return dt.strftime("%Y%m%d")
    if cycle == "M":
        return dt.strftime("%Y%m")
    if cycle == "Q":
        quarter = ((dt.month - 1) // 3) + 1
        return f"{dt.year}Q{quarter}"
    if cycle == "Y":
        return dt.strftime("%Y")
    return dt.strftime("%Y%m%d")


def fetch_bok_timeseries(
    series_spec: str, start_date: str | None = None, end_date: str | None = None
) -> pd.DataFrame:
    """
    Fetch Bank of Korea ECOS time-series.

    series_spec format: "{STAT_CODE}|{CYCLE}|{ITEM_CODE1}"
    """
    if not BOK_API_KEY:
        return pd.DataFrame()

    parts = series_spec.split("|")
    if len(parts) < 3:
        return pd.DataFrame()

    stat_code, cycle, item_code1 = parts[0], parts[1], parts[2]
    start = _to_bok_cycle_date(start_date, cycle)
    end = _to_bok_cycle_date(end_date, cycle)

    if not start:
        if cycle == "D":
            start = "19000101"
        elif cycle == "Q":
            start = "1900Q1"
        else:
            start = "190001"
    if not end:
        now = datetime.now()
        if cycle == "D":
            end = now.strftime("%Y%m%d")
        elif cycle == "Q":
            end = f"{now.year}Q{((now.month - 1) // 3) + 1}"
        else:
            end = now.strftime("%Y%m")

    url = (
        f"https://ecos.bok.or.kr/api/StatisticSearch/{BOK_API_KEY}/json/kr/1/100000/"
        f"{stat_code}/{cycle}/{start}/{end}/{item_code1}"
    )

    try:
        resp = requests.get(url, timeout=12).json()
        rows = resp.get("StatisticSearch", {}).get("row", [])
        if not rows:
            return pd.DataFrame()

        data = []
        for row in rows:
            value_raw = row.get("DATA_VALUE")
            time_raw = row.get("TIME")
            if value_raw in (None, "") or time_raw in (None, ""):
                continue
            try:
                value = float(value_raw)
            except Exception:
                continue
            dt = _parse_bok_time_value(str(time_raw), cycle)
            if dt is None:
                continue
            data.append({"date": dt, "value": value})

        if not data:
            return pd.DataFrame()

        df = pd.DataFrame(data).sort_values("date")
        df = df.drop_duplicates(subset="date", keep="last")
        df.set_index("date", inplace=True)
        df.columns = [series_spec]
        return df
    except Exception:
        return pd.DataFrame()


def align_timeseries_data(data_dict: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    여러 시계열 데이터를 하나의 DataFrame으로 정렬하고 forward-fill을 적용합니다.
    """
    if not data_dict:
        return pd.DataFrame()

    # tz-aware -> tz-naive 변환 + 비어있는 DF 필터링
    normalized_dfs = {}
    for name, df in data_dict.items():
        if df.empty:
            continue
        idx = df.index
        if idx.tz is not None:
            idx = idx.tz_localize(None)
        normalized_dfs[name] = df.copy()
        normalized_dfs[name].index = idx

    if not normalized_dfs:
        return pd.DataFrame()

    # 모든 인덱스 합집합 구하기 (반복 union)
    combined_index = pd.DatetimeIndex([])
    for df in normalized_dfs.values():
        combined_index = combined_index.union(df.index)

    combined_index = combined_index.sort_values()

    # 결과 DataFrame 생성
    aligned_data = pd.DataFrame(index=combined_index)

    for indicator, df in normalized_dfs.items():
        if len(df.columns) > 0:
            aligned_data[indicator] = df.iloc[:, 0]

    # Forward-fill & 전체 NaN 행 제거
    aligned_data = aligned_data.ffill().dropna(how="all")

    return aligned_data


def build_timeseries_by_frequency(
    data_dict: dict[str, pd.DataFrame], metadata_dict: dict[str, dict[str, Any]]
) -> dict[str, dict[str, dict[str, float | None]]]:
    """Build raw timeseries grouped by frequency without forward-fill."""
    output: dict[str, dict[str, dict[str, float | None]]] = {
        "daily": {},
        "monthly": {},
        "quarterly": {},
    }

    for indicator, df in data_dict.items():
        if df.empty:
            continue
        frequency = (metadata_dict.get(indicator) or {}).get("frequency", "daily")
        if frequency == "quarterly":
            group_key = "quarterly"
        elif frequency == "monthly":
            group_key = "monthly"
        else:
            group_key = "daily"

        series = df.iloc[:, 0].dropna()
        if series.empty:
            continue

        output[group_key][indicator] = {
            pd.to_datetime(idx).strftime("%Y-%m-%d"): _to_float_or_none(val)
            for idx, val in series.items()
        }

    # Keep misspelled alias for compatibility with client-side prompt expectations.
    output["quaterly"] = output["quarterly"]
    return output


def build_micro_indicator_info_list() -> list[dict[str, str]]:
    """Return indicator code/description pairs from indicator_list.py."""
    info_list: list[dict[str, str]] = []
    mappings = [
        YFINANCE_INDICATORS,
        FRED_INDICATORS,
        FRED_YOY_INDICATORS,
        BOK_INDICATORS,
        BOK_YOY_INDICATORS,
    ]

    for indicator_map in mappings:
        for indicator_code, value in indicator_map.items():
            info_list.append(
                {
                    "indicator_code": indicator_code,
                    "description": value[1],
                }
            )

    info_list.sort(key=lambda x: x["indicator_code"])
    return info_list


@mcp.tool(
    name="get_micro_indicator_info_list",
    description="indicator_list.py를 읽어 지표 코드와 설명 목록을 반환합니다.",
)
async def get_micro_indicator_info_list() -> list[dict[str, str]]:
    """Return indicator code/description pairs only."""
    return build_micro_indicator_info_list()


@mcp.tool(
    name="get_micro_indicator_timeseries",
    description="지표 시계열 데이터를 조회합니다.",
)
async def get_micro_indicator_timeseries(
    indicators: list[str] | None = None,
    period: str = "1mo",
    start_date: str | None = None,
    end_date: str | None = None,
    include_raw_timeseries: bool = True,
) -> dict:
    """
    시장 지표의 시계열 데이터를 반환합니다.

    Args:
        indicators: 조회할 지표 목록 (None이면 전체 조회)
        period: 조회 기간 ("1mo", "3mo", "6mo", "1y", "2y", "5y") - 기본값: "1mo"
        start_date: 시작일 (YYYY-MM-DD 형식, 선택)
        end_date: 종료일 (YYYY-MM-DD 형식, 선택)
    Returns:
        시계열 데이터와 메타데이터를 포함한 딕셔너리
    """
    import asyncio
    from datetime import timedelta

    # Validate period parameter
    valid_periods = ["1mo", "3mo", "6mo", "1y", "2y", "5y", "10y"]
    if period not in valid_periods:
        return {
            "error": f"Invalid period. Use one of: {', '.join(valid_periods)}",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    # Include yield_curve in default list
    special_indicators = ["yield_curve"]

    # Determine which indicators to fetch
    if indicators is None:
        requested_indicators = (
            list(YFINANCE_INDICATORS.keys())
            + list(FRED_INDICATORS.keys())
            + list(FRED_YOY_INDICATORS.keys())
            + list(BOK_INDICATORS.keys())
            + list(BOK_YOY_INDICATORS.keys())
            + special_indicators
        )
    else:
        requested_indicators = indicators

    # Calculate date range if not provided
    if start_date is None and end_date is None:
        # Use period parameter
        end_dt = datetime.now()
        if period == "1mo":
            start_dt = end_dt - timedelta(days=30)
        elif period == "3mo":
            start_dt = end_dt - timedelta(days=90)
        elif period == "6mo":
            start_dt = end_dt - timedelta(days=180)
        elif period == "1y":
            start_dt = end_dt - timedelta(days=365)
        elif period == "2y":
            start_dt = end_dt - timedelta(days=730)
        elif period == "5y":
            start_dt = end_dt - timedelta(days=1825)
        elif period == "10y":
            start_dt = end_dt - timedelta(days=3650)
        else:
            start_dt = end_dt - timedelta(days=30)

        start_date = start_dt.strftime("%Y-%m-%d")
        end_date = end_dt.strftime("%Y-%m-%d")

    # Collect time-series data for each indicator
    all_data = {}
    errors = {}
    indicator_metadata = {}

    for indicator in requested_indicators:
        try:
            # Small delay to avoid rate limiting
            await asyncio.sleep(0.1)

            df, metadata, error = __get_indicator_data(
                indicator,
                period=period,
                start_date=start_date,
                end_date=end_date,
            )
            if error:
                errors[indicator] = error
                continue
            if df.empty:
                errors[indicator] = "No data returned"
                continue

            target_key = "yield_curve_spread" if indicator == "yield_curve" else indicator
            all_data[target_key] = df
            if metadata:
                indicator_metadata[target_key] = metadata

        except Exception as e:
            errors[indicator] = str(e)

    # Check if any data was collected
    if not all_data:
        return {
            "error": "No data collected for any indicator",
            "failed_indicators": errors,
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    # Align all time-series data
    try:
        aligned_data = align_timeseries_data(all_data)
    except Exception as e:
        return {
            "error": f"Failed to align data: {str(e)}",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    if aligned_data.empty:
        return {
            "error": "Aligned data is empty",
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    snapshot_values: dict[str, Any] = {}
    for indicator, df in all_data.items():
        if df.empty:
            continue
        series = df.iloc[:, 0].dropna()
        if series.empty:
            continue
        latest_idx = pd.to_datetime(series.index[-1])
        snapshot_values[indicator] = {
            "value": _to_float_or_none(series.iloc[-1]),
            "as_of": latest_idx.strftime("%Y-%m-%d"),
            "staleness_days": int((datetime.now(timezone.utc).date() - latest_idx.date()).days),
        }

    timeseries_by_frequency = build_timeseries_by_frequency(all_data, indicator_metadata)

    # Format response
    response = {
        "metadata": {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "period": period,
            "start_date": start_date,
            "end_date": end_date,
            "requested_indicators": requested_indicators,
            "successful_indicators": list(all_data.keys()),
            "failed_indicators": errors if errors else None,
            "business_days_count": len(aligned_data),
            "indicator_metadata": indicator_metadata,
        },
        "snapshot_values": snapshot_values,
        "timeseries": timeseries_by_frequency if include_raw_timeseries else None,
    }

    return response


@mcp.resource("market://status")
async def market_status() -> str:
    """Get current market status"""
    now = datetime.now()
    hour = now.hour

    # Simple market hours check (US Eastern Time approximation)
    if 9 <= hour < 16:
        status = "OPEN"
    else:
        status = "CLOSED"

    return f"Market Status: {status} at {now.strftime('%Y-%m-%d %H:%M:%S')}"


def _tool_registry() -> dict[str, Any]:
    """Return callable tool registry for compatibility HTTP routes."""
    return {
        "get_stock_price": get_stock_price,
        "get_stock_timeseries": get_stock_timeseries,
        "get_company_financials": get_company_financials,
        "search_stocks": search_stocks,
        "get_market_indicators": get_market_indicators,
        "get_micro_indicator_info_list": get_micro_indicator_info_list,
        "get_micro_indicator_timeseries": get_micro_indicator_timeseries,
    }


async def _invoke_registered_tool(name: str, arguments: dict[str, Any]) -> Any:
    """Invoke a registered MCP tool or raise KeyError if missing."""
    tool_functions = _tool_registry()
    if name not in tool_functions:
        raise KeyError(f"Tool {name} not found. Available: {list(tool_functions.keys())}")

    tool_obj = tool_functions[name]
    if hasattr(tool_obj, "fn"):
        return await tool_obj.fn(**arguments)
    return await tool_obj(**arguments)


@mcp.custom_route("/health", methods=["GET"])
async def health_route(request):
    """Health check route exposed alongside the MCP endpoint."""
    from starlette.responses import JSONResponse

    return JSONResponse({"status": "healthy", "server": "Market Data MCP"})


@mcp.custom_route("/call-tool", methods=["POST"])
async def call_tool_route(request):
    """Compatibility route for legacy HTTP tool invocations."""
    import json

    from starlette.responses import JSONResponse

    try:
        payload = await request.json()
        name = payload.get("name")
        arguments = payload.get("arguments") or {}
        result = await _invoke_registered_tool(name, arguments)
        return JSONResponse(
            {"content": [{"type": "text", "text": json.dumps(result, default=str)}]}
        )
    except KeyError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=404)
    except Exception as exc:
        return JSONResponse({"detail": str(exc)}, status_code=500)


# Run the server
if __name__ == "__main__":

    port = int(os.getenv("MCP_SERVER_PORT", "8001"))
    mcp.run(transport="http", host="0.0.0.0", port=port, path="/mcp")

