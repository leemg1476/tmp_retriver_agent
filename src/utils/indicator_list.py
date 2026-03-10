"""Re-export the root indicator catalog from the package namespace."""

from pathlib import Path
import sys


ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from indicator_list import (  # noqa: E402
    BOK_INDICATORS,
    BOK_YOY_INDICATORS,
    FRED_INDICATORS,
    FRED_YOY_INDICATORS,
    YFINANCE_INDICATORS,
)

__all__ = [
    "YFINANCE_INDICATORS",
    "FRED_INDICATORS",
    "FRED_YOY_INDICATORS",
    "BOK_INDICATORS",
    "BOK_YOY_INDICATORS",
]
