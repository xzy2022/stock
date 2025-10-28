import warnings
import argparse
from datetime import datetime
from typing import Optional

warnings.filterwarnings("ignore", category=UserWarning, module="akshare")

from stock_analysis.data_sources import resolve_stock
from stock_analysis.metrics import MetricOutput, compute_metrics


def _format_billion(value: Optional[float]) -> str:
    if value is None:
        return "--"
    return f"{value / 1e8:.2f} 亿元"


def _format_number(value: Optional[float]) -> str:
    if value is None:
        return "--"
    return f"{value:.2f}"


def _format_percent(value: Optional[float]) -> str:
    if value is None:
        return "--"
    return f"{value:.2f}%"


def _format_date(date_value: Optional[datetime]) -> str:
    if date_value is None:
        return "--"
    return date_value.strftime("%Y-%m-%d")


def _print_consensus(result: MetricOutput) -> None:
    consensus = result.consensus
    if not consensus.entries:
        print("一致预期净利润: 暂无数据")
        return

    print("一致预期净利润:")
    for entry in consensus.entries:
        value = (
            f"{entry.average_net_profit / 1e8:.2f} 亿元"
            if entry.average_net_profit is not None
            else "--"
        )
        print(
            f"- {entry.year}年 平均预测 {value} （{entry.institution_count} 家机构）"
        )

    if consensus.institutions:
        unique_institutions = sorted(set(consensus.institutions))
        print(
            f"机构列表（{len(unique_institutions)} 家去重）: "
            + ", ".join(unique_institutions)
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="通过同花顺代码/名称计算A股核心指标（免费数据源）"
    )
    parser.add_argument(
        "query",
        help="股票编号（例如 600519 或 SH600519）或名称（例如 贵州茅台）",
    )
    args = parser.parse_args()

    identity = resolve_stock(args.query)
    result = compute_metrics(identity)

    print(f"股票: {identity.code}.{identity.exchange} {identity.name}")
    print(f"最新财报日期: {_format_date(result.latest_report_date)}")
    print()

    metrics = result.metrics
    print("核心指标（TTM优先）:")
    print(
        f"- 净利润(Net Profit, TTM): {_format_billion(metrics.get('net_profit_ttm'))}"
    )
    print(
        f"- 净利润增速(Net Profit Growth, YoY TTM): {_format_percent(metrics.get('net_profit_growth_ttm_pct'))}"
    )
    print(f"- 每股收益(EPS, TTM): {_format_number(metrics.get('eps_ttm'))} 元")
    print(
        f"- 每股收益增速(EPS Growth, YoY TTM): {_format_percent(metrics.get('eps_growth_ttm_pct'))}"
    )
    print(
        f"- 毛利率(Gross Margin, TTM): {_format_percent(metrics.get('gross_margin_ttm_pct'))}"
    )
    print(
        f"- 净利率(Net Margin, TTM): {_format_percent(metrics.get('net_margin_ttm_pct'))}"
    )
    print(f"- 市盈率(PE, TTM): {_format_number(metrics.get('pe_ttm'))}")
    print(f"- PEG(Price/Earnings to Growth): {_format_number(metrics.get('peg'))}")

    eps_spot = metrics.get("eps_ttm_from_snapshot")
    if eps_spot is not None and metrics.get("eps_ttm") is not None:
        if abs(eps_spot - metrics["eps_ttm"]) > 0.01:
            print(
                "  注: 行情接口EPS(TTM)={spot:.2f}，与根据财报计算的EPS(TTM)={calc:.2f}存在差异，"
                "可能由于数据更新时点不同或口径差异".format(
                    spot=eps_spot, calc=metrics["eps_ttm"]
                )
            )

    print()
    _print_consensus(result)

    if result.warnings:
        print()
        print("警告:")
        for warn in result.warnings:
            print(f"- {warn}")


if __name__ == "__main__":
    main()
