---
name: screener
description: 按行情字段、估值、市值、区间涨幅和技术信号筛选 A 股。支持 Python 比较表达式、and/or/not、12 种技术信号及 value/small_cap/momentum 模板。当前行情源不提供 ROE、PS 或财务成长指标。
---

# A 股股票筛选器

从新浪按代码顺序分页获取全市场行情，核对总数后缓存 300 秒。
缺页、风控或无法核对总数时明确失败，不把部分股票当成全市场。
默认排除名称含 ST 的股票，技术信号之间及其与 `where` 之间均为 AND。

## 使用方式

以下命令在本 Skill 目录运行；也可以从任意目录传入 main.py 的绝对路径。

```bash
python main.py screen --where "0<pe<20 and pb<2 and total_mv>50"
python main.py screen --where "10<pe<30" --sort pe --top 20
python main.py screen --where "pct_change>0" --signals macd_golden,above_ma20
python main.py screen --strategy value
python main.py screen --strategy momentum --codes 000001,600519
python main.py list
```

`--where` 使用一个表达式组合条件。支持 `>`、`<`、`>=`、`<=`、`==`、`!=`、
`in`、`not in`、数值算术及 `and/or/not`；不支持 `between`、函数调用或属性访问。
字符串条件示例：`code in ['000001', '600519']`。未知字段、信号或排序字段会报错。

## 字段与单位

| 字段 | 含义 / 单位 |
| --- | --- |
| code / name | 六位代码 / 名称 |
| price / change | 价格 / 涨跌额，元 |
| pct_change / turnover | 涨跌幅 / 换手率，百分数 |
| pe / pb | 新浪 per 映射的市盈率 / 市净率 |
| total_mv / circ_mv | 总市值 / 流通市值，**亿元** |
| volume / amount | 成交量，股 / 成交额，元 |
| change_5d / change_20d | 最近 5 / 20 个交易日涨幅，百分数，按需取 K 线计算 |

数据源 API 的 `total_mv/circ_mv` 为万元；筛选器将其转换为亿元。
不支持 `roe`、`ps`、`volume_ratio`。`growth` 模板因缺少 ROE 暂停提供，调用时明确报错。
`value` 要求 `0<pe<20`，排除 PE 非正数的股票；`small_cap` 不要求盈利。

## 技术信号

| 信号 | 最近一根 K 线的判断 |
| --- | --- |
| ma_cross | MA5 从不高于 MA20 变为高于 MA20 |
| macd_golden / macd_death | DIF 上穿 / 下穿 DEA，至少 35 根 K 线 |
| above_ma20 / above_ma60 | 收盘价高于对应均线 |
| volume_break / volume_shrink | 成交量大于前 5 根均量的 2 倍 / 小于其 0.5 倍 |
| rsi_oversold / rsi_overbought | 6 日 RSI 小于 20 / 大于 80 |
| kdj_golden | K 上穿 D，9 日窗口 |
| new_high_60 | 收盘价超过此前 60 根 K 线的最高价，需要至少 61 根 |
| limit_up | 按代码板块及 ST 名称估算涨停价，精确到分；不覆盖上市初期等无涨跌幅限制情形 |

K 线不足或缺失时信号不匹配。每只股票的多个信号共用一次缓存读取，不截取前 500 只。

## Python API

从仓库根目录运行（外部脚本需先将仓库根目录加入 sys.path）：

```python
from skills import load_skill

screener = load_skill("05-quant/screener")
result = screener.screen(
    where="0<pe<20 and total_mv>50",
    signals=["macd_golden", "above_ma20"],
    top_n=30,
)
```

依赖见本目录 requirements.txt；K 线 parquet 缓存还需要 pyarrow。
