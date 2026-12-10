# 可运行示例

以下 Python 示例从仓库根目录运行。

## 行情与全市场筛选

```python
from skills import load_skill
ds = load_skill("01-infra/astock-data-source")
quote = ds.get_realtime("000001")
print(quote)

stocks = ds.get_realtime_all()
ds.require_complete_market(stocks)
selected = stocks[(stocks["pe"] > 0) & (stocks["pe"] < 20)]
print(selected[["code", "name", "price", "pe", "total_mv_yi"]].head(20))
```

## K 线缓存与技术信号

```python
from skills import load_skill
ds = load_skill("01-infra/astock-data-source")
cache = load_skill("01-infra/astock-cache")
technical = load_skill("04-stock-analysis/stock-technical-analysis")

df = cache.kline_get_or_fetch("000001", ds.get_kline, days=120)
print(technical.analyze_trend(df.copy()))
print(technical.check_signal_for_code("000001", "above_ma20", df=df))
```

## 限页诊断

```python
from skills import load_skill
ds = load_skill("01-infra/astock-data-source")
sample = ds.get_realtime_all(max_pages=1)
print(len(sample), sample.attrs)
# 该样本通常不完整，不能当成全市场筛选输入。
```
