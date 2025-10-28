"""
Core metric computation logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .consensus import ConsensusResult, parse_consensus_from_html, summarise_consensus
from .data_sources import (
    StockIdentity,
    fetch_financial_indicators,
    fetch_profit_forecast_page,
    fetch_spot_snapshot,
)
from .utils import percent, safe_divide


@dataclass
class MetricOutput:
    identity: StockIdentity
    latest_report_date: Optional[pd.Timestamp]
    metrics: Dict[str, Any]
    consensus: ConsensusResult
    warnings: List[str]


def _prepare_financial_df(raw_df: pd.DataFrame) -> pd.DataFrame:
    df = raw_df.copy()
    df = df[df["REPORT_DATE"].notna()]
    df["REPORT_DATE"] = pd.to_datetime(df["REPORT_DATE"])
    df = df.sort_values("REPORT_DATE")
    df["REPORT_YEAR"] = df["REPORT_DATE"].dt.year
    numeric_columns = [
        "PARENTNETPROFIT",
        "TOTALOPERATEREVE",
        "MLR",
        "EPSJB",
        "PARENTNETPROFITTZ",
        "TOTALOPERATEREVETZ",
        "XSMLL",
        "XSJLL",
    ]
    for col in numeric_columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _quarter_values(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        return pd.Series(dtype=float)
    series = df[column]
    quarter = series.groupby(df["REPORT_YEAR"]).diff()
    quarter = quarter.fillna(series)
    return quarter


def _ttm(series: pd.Series) -> Tuple[Optional[float], Optional[float]]:
    cleaned = series.dropna()
    if cleaned.empty or len(cleaned) < 4:
        return None, None
    last_four = cleaned.iloc[-4:]
    current = float(last_four.sum())
    if len(cleaned) < 8:
        return current, None
    prev_four = cleaned.iloc[-8:-4]
    if len(prev_four) < 4:
        return current, None
    previous = float(prev_four.sum())
    return current, previous


def _extract_spot_metric(snapshot: pd.DataFrame, keyword: str) -> Optional[float]:
    if snapshot is None or snapshot.empty:
        return None
    mask = snapshot["item"].astype(str).str.contains(keyword, na=False, regex=False)
    if not mask.any():
        return None
    raw_value = snapshot.loc[mask, "value"].iloc[0]
    try:
        return float(raw_value)
    except (TypeError, ValueError):
        return None


def compute_metrics(identity: StockIdentity) -> MetricOutput:
    warnings: List[str] = []

    try:
        financial_raw = fetch_financial_indicators(identity)
    except Exception as exc:  # pragma: no cover - network errors
        financial_raw = pd.DataFrame()
        warnings.append(f"东财财务指标获取失败: {exc}")

    if financial_raw.empty:
        warnings.append("缺少财务指标数据，无法计算核心指标")
        consensus = ConsensusResult(entries=[], institutions=[], raw_table=None)
        return MetricOutput(
            identity=identity,
            latest_report_date=None,
            metrics={},
            consensus=consensus,
            warnings=warnings,
        )

    financial_df = _prepare_financial_df(financial_raw)
    latest_report_date = financial_df["REPORT_DATE"].max()

    quarter_net_profit = _quarter_values(financial_df, "PARENTNETPROFIT")
    quarter_revenue = _quarter_values(financial_df, "TOTALOPERATEREVE")
    quarter_gross_profit = _quarter_values(financial_df, "MLR")
    quarter_eps = _quarter_values(financial_df, "EPSJB")

    net_profit_ttm, net_profit_prev_ttm = _ttm(quarter_net_profit)
    if net_profit_ttm is None:
        warnings.append("无法计算TTM净利润：近四期数据缺失")

    revenue_ttm, _ = _ttm(quarter_revenue)
    gross_profit_ttm, _ = _ttm(quarter_gross_profit)
    eps_ttm, eps_prev_ttm = _ttm(quarter_eps)
    if eps_ttm is None:
        warnings.append("无法计算TTM每股收益：近四期数据缺失")

    net_profit_growth = None
    if (
        net_profit_ttm is not None
        and net_profit_prev_ttm is not None
        and net_profit_prev_ttm != 0
    ):
        net_profit_growth = percent(
            net_profit_ttm - net_profit_prev_ttm, abs(net_profit_prev_ttm)
        )
    elif net_profit_prev_ttm is None:
        warnings.append("近四期净利润不足以计算TTM同比增速")

    eps_growth = None
    if (
        eps_ttm is not None
        and eps_prev_ttm is not None
        and eps_prev_ttm != 0
    ):
        eps_growth = percent(eps_ttm - eps_prev_ttm, abs(eps_prev_ttm))
    elif eps_prev_ttm is None:
        warnings.append("近四期EPS数据不足以计算TTM增速")

    gross_margin = percent(gross_profit_ttm, revenue_ttm)
    if gross_margin is None:
        warnings.append("毛利率计算失败（可能缺少收入或毛利润）")

    net_margin = percent(net_profit_ttm, revenue_ttm)
    if net_margin is None:
        warnings.append("净利率计算失败（可能缺少收入或净利润）")

    try:
        snapshot = fetch_spot_snapshot(identity)
    except Exception as exc:  # pragma: no cover - network errors
        snapshot = pd.DataFrame()
        warnings.append(f"东财个股行情获取失败: {exc}")

    pe_ttm = _extract_spot_metric(snapshot, "市盈率(TTM)")
    if pe_ttm is None:
        warnings.append("未能获取市盈率(TTM)")

    eps_ttm_spot = _extract_spot_metric(snapshot, "每股收益")

    peg = None
    if pe_ttm is not None and net_profit_growth not in {None, 0}:
        peg = pe_ttm / net_profit_growth
    elif net_profit_growth in {None, 0}:
        warnings.append("PEG计算失败：净利润增速缺失或为0")

    forecast_html, forecast_warning = fetch_profit_forecast_page(identity)
    if forecast_warning:
        warnings.append(forecast_warning)

    consensus_table = parse_consensus_from_html(forecast_html)
    if consensus_table is None:
        warnings.append("未能解析同花顺一致预期表格")
    consensus = summarise_consensus(consensus_table)

    metrics: Dict[str, Any] = {
        "net_profit_ttm": net_profit_ttm,
        "net_profit_growth_ttm_pct": net_profit_growth,
        "eps_ttm": eps_ttm,
        "eps_growth_ttm_pct": eps_growth,
        "gross_margin_ttm_pct": gross_margin,
        "net_margin_ttm_pct": net_margin,
        "pe_ttm": pe_ttm,
        "peg": peg,
        "eps_ttm_from_snapshot": eps_ttm_spot,
    }

    return MetricOutput(
        identity=identity,
        latest_report_date=latest_report_date,
        metrics=metrics,
        consensus=consensus,
        warnings=warnings,
    )
