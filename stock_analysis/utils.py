"""
Shared utility helpers for data parsing and numeric conversions.
"""

from __future__ import annotations

import math
from typing import Optional


def parse_chinese_number(value) -> Optional[float]:
    """
    Convert strings like ``'937.75亿'`` or ``'12.3万'`` to absolute RMB values.

    Returns ``None`` if the conversion fails.
    """

    if value is None:
        return None
    if isinstance(value, (int, float)) and not math.isnan(value):
        return float(value)

    text = str(value).strip()
    if not text or text in {"--", "-", "nan"}:
        return None

    text = text.replace(",", "")

    multipliers = {
        "万亿": 1e12,
        "亿": 1e8,
        "万": 1e4,
        "千": 1e3,
    }

    multiplier = 1.0
    for suffix, factor in multipliers.items():
        if text.endswith(suffix):
            text = text[: -len(suffix)]
            multiplier = factor
            break

    try:
        return float(text) * multiplier
    except ValueError:
        return None


def safe_divide(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator in {None, 0}:
        return None
    return numerator / denominator


def percent(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    ratio = safe_divide(numerator, denominator)
    if ratio is None:
        return None
    return ratio * 100.0
