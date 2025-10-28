# 股票指标命令行工具执行流程

本文档说明 `stock_metrics_cli.py`如何利用公开免费数据源计算A股指标。

## 运行前提

* 已安装 `akshare`、`pandas`、`requests`、`beautifulsoup4`和 `html5lib`包的Python环境
* 可访问东方财富网和同花顺数据接口的网络环境

## 运行时步骤

1. **参数解析**

   `stock_metrics_cli.py`读取单个位置参数(`query`)，可以是：

   * 6位股票代码
   * 带交易所前缀的代码(如 `SH600519`)
   * 股票名称
2. **股票代码解析**

   脚本调用 `stock_analysis.data_sources.resolve_stock`将用户输入标准化为包含规范代码、交易所和公司名称的 `StockIdentity`对象。内部实现：

   * 获取(并缓存)最新的A股代码/名称映射表(`ak.stock_info_a_code_name`)
   * 当未明确提供交易所时自动推测所属交易所
3. **指标计算**

   `stock_analysis.metrics.compute_metrics`驱动所有下游数据采集：

   * 下载东方财富财务指标表(`ak.stock_financial_analysis_indicator_em`)，将累计报表转换为季度值，并计算净利润、每股收益、毛利率等指标的TTM值
   * 通过 `ak.stock_individual_spot_xq`获取东方财富实时快照数据，提取PE(TTM)等市场衍生比率，并交叉验证EPS(TTM)
   * 请求同花顺盈利预测页面，解析机构一致预期的净利润表格，汇总年度预期数据及参与预测的机构名单
   * 当必需数据缺失或HTTP请求失败时收集警告信息
4. **控制台输出**

   在 `compute_metrics`返回后，命令行工具格式化输出：

   * 股票身份信息和最新财务报告日期
   * 关键TTM指标(同时显示中文标签和英文缩写)
   * 一致预期的净利润预测及去重后的机构名单
   * 警告信息(如有)，说明缺失值或数据获取问题
   * 当实时行情得出的EPS(TTM)与财务数据计算的EPS(TTM)存在差异时的特别标注(通常反映数据时效差异)
5. **退出**

   脚本在所有信息输出后以状态码 `0`退出；仅当Python遇到未捕获异常(如未被上游处理的网络超时)时才会返回非零退出码

## 快速使用示例

```
python stock_metrics_cli.py 600519
python stock_metrics_cli.py 贵州茅台
```
