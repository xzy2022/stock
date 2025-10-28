"""
Utilities for retrieving publicly available A-share market data.

The functions in this module rely on the ``akshare`` package as a thin wrapper
around various public data endpoints (mainly Eastmoney and 同花顺). The helper
functions keep network access in one place and normalise minor differences in
identifier formats.
"""

from __future__ import annotations

import functools
import logging
import re
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import akshare as ak
import pandas as pd
import requests

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class StockIdentity:
    """Normalised representation of an A-share security."""

    code: str  # e.g. "600519"
    exchange: str  # e.g. "SH" or "SZ"
    name: str  # Human readable short name

    @property
    def em_symbol(self) -> str:
        """Return symbol in the format required by Eastmoney (e.g. 600519.SH)."""

        return f"{self.code}.{self.exchange}"

    @property
    def xq_symbol(self) -> str:
        """Return symbol in the format required by Eastmoney quote API (e.g. sh600519)."""

        return f"{self.exchange.lower()}{self.code}"


@functools.lru_cache(maxsize=1)
def _code_name_mapping() -> pd.DataFrame:
    """
    Retrieve the latest A-share code/name mapping.

    The result is cached in-memory to avoid repeated, slow downloads.
    """

    mapping = ak.stock_info_a_code_name()
    mapping.columns = ["code", "name"]
    mapping["code"] = mapping["code"].astype(str).str.zfill(6)
    return mapping


def _guess_exchange_from_code(code: str) -> Optional[str]:
    if not re.fullmatch(r"\d{6}", code):
        return None
    first_char = code[0]
    if first_char in {"5", "6", "9"}:
        return "SH"
    if first_char in {"0", "3"}:
        return "SZ"
    if first_char in {"4", "8"}:  # Beijing exchange
        return "BJ"
    return None


def resolve_stock(query: str) -> StockIdentity:
    """
    Resolve a 同花顺股票编号 (or name) to a :class:`StockIdentity`.

    Parameters
    ----------
    query:
        6-digit ticker, ticker with exchange prefix (e.g. ``SH600519``), or company name.

    Raises
    ------
    ValueError:
        If the stock cannot be found or the exchange cannot be determined.
    """

    if not query:
        raise ValueError("股票代码或名称不能为空")

    q = query.strip()
    if not q:
        raise ValueError("股票代码或名称不能为空")

    upper_q = q.upper()

    exchange = None
    code = None

    if re.fullmatch(r"(SH|SZ|BJ)\d{6}", upper_q):
        exchange = upper_q[:2]
        code = upper_q[2:]
    elif re.fullmatch(r"\d{6}", upper_q):
        code = upper_q
        exchange = _guess_exchange_from_code(code)
    else:
        mapping = _code_name_mapping()
        match = mapping[mapping["name"] == q]
        if match.empty:
            match = mapping[mapping["name"].str.contains(q, case=False, na=False)]
        if match.empty:
            raise ValueError(f"未能匹配到股票名称: {q}")
        code = match.iloc[0]["code"]
        exchange = _guess_exchange_from_code(code)

    if code is None or exchange is None:
        raise ValueError(f"无法解析股票标识: {query}")

    # Retrieve actual name for completeness
    mapping = _code_name_mapping()
    name_row = mapping[mapping["code"] == code]
    name = name_row.iloc[0]["name"] if not name_row.empty else q

    return StockIdentity(code=code, exchange=exchange, name=name)


def fetch_financial_indicators(identity: StockIdentity) -> pd.DataFrame:
    """
    Fetch the Eastmoney financial indicator table for the given stock.

    Returns the raw DataFrame from ``ak.stock_financial_analysis_indicator_em``.
    """

    LOGGER.debug("Fetching financial indicators for %s", identity.em_symbol)
    return ak.stock_financial_analysis_indicator_em(symbol=identity.em_symbol)


def fetch_spot_snapshot(identity: StockIdentity) -> pd.DataFrame:
    """
    Fetch the Eastmoney real-time snapshot (individual quote) table.

    Returns a two-column DataFrame with ``item`` and ``value`` columns.
    """

    LOGGER.debug("Fetching spot snapshot for %s", identity.xq_symbol)
    return ak.stock_individual_spot_xq(symbol=identity.xq_symbol)


def fetch_profit_forecast_page(identity: StockIdentity) -> Tuple[str, Optional[str]]:
    """
    Download the 同花顺盈利预测页面 HTML.

    Returns a tuple of the raw HTML text and a warning (if any).
    """

    url = f"https://basic.10jqka.com.cn/new/{identity.code}/worth.html"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0 Safari/537.36"
        )
    }
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:  # pragma: no cover - network errors
        warning = f"无法获取同花顺盈利预测页面: {exc}"
        LOGGER.warning(warning)
        return "", warning

    response.encoding = "gbk"
    return response.text, None
