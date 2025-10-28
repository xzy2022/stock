"""
Helpers for parsing 同花顺 consensus profit forecasts.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import StringIO
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .utils import parse_chinese_number


@dataclass
class ConsensusEntry:
    year: str
    average_net_profit: Optional[float]
    unit: str
    institution_count: int


@dataclass
class ConsensusResult:
    entries: List[ConsensusEntry]
    institutions: List[str]
    raw_table: Optional[pd.DataFrame] = None


def _flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        flattened = []
        for first, second in df.columns:
            first_str = str(first).strip()
            second_str = str(second).strip()
            if not second_str or second_str.lower() == "nan" or first_str == second_str:
                flattened.append(first_str)
            else:
                flattened.append(f"{first_str}{second_str}")
        df = df.copy()
        df.columns = flattened
    return df


def parse_consensus_from_html(html: str) -> Optional[pd.DataFrame]:
    """
    Try to extract the 业绩预测详表-机构 table from the 同花顺页面.

    Returns ``None`` if parsing fails.
    """

    if not html:
        return None

    try:
        tables = pd.read_html(StringIO(html), flavor="bs4")
    except ValueError:
        return None

    for table in tables:
        flat = _flatten_columns(table)
        joined = "".join(flat.columns.astype(str))
        if "净利润" in joined:
            return flat
    return None


def summarise_consensus(table: pd.DataFrame) -> ConsensusResult:
    """
    Produce a lightweight summary: per-year average net profit and institution list.
    """

    if table is None or table.empty:
        return ConsensusResult(entries=[], institutions=[], raw_table=table)

    institutions_col = next(
        (col for col in table.columns if "券商" in str(col)), table.columns[0]
    )
    institutions = (
        table[institutions_col]
        .astype(str)
        .str.strip()
        .replace({"nan": ""})
        .tolist()
    )
    institutions = [name for name in institutions if name]

    net_profit_columns: Dict[str, str] = {}
    for col in table.columns:
        col_str = str(col)
        if "净利润" in col_str:
            year = "".join(filter(str.isdigit, col_str)) or col_str
            net_profit_columns[year] = col

    entries: List[ConsensusEntry] = []
    for year, column in sorted(net_profit_columns.items()):
        series = table[column]
        values = [
            parse_chinese_number(value) for value in series
        ]
        numeric_values = [value for value in values if value is not None]
        average = sum(numeric_values) / len(numeric_values) if numeric_values else None
        entries.append(
            ConsensusEntry(
                year=year,
                average_net_profit=average,
                unit="元",
                institution_count=len(series.dropna()),
            )
        )

    return ConsensusResult(entries=entries, institutions=institutions, raw_table=table)
