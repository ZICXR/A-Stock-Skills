# astock-data-source API

从仓库根目录导入；含连字符或数字前缀的目录不能用于 Python 的 from/import 语法：

```python
from skills import load_skill
ds = load_skill("01-infra/astock-data-source")
```

## get_realtime(code)

依次尝试腾讯 ifzq（最新日 K 线）、新浪 hq、东财 push2。源失败后尝试下一源，所有源失败抛 RuntimeError。
SOURCE_FAIL_COUNT 只记录连续失败次数，并未禁用或永久跳过源。

返回字典的字段通常包括 `code/name/price/open/high/low/pre_close/volume/pct_change/source`。
字段由实际数据源决定，可能不齐全。`volume` 为股，`amount`（若有）为元，`amount_yi` 为亿元。
当前这些单股适配器不返回市值、PE、PB，调用方应判断字段是否存在。

## get_realtime_all(max_pages=None)

新浪 Market Center 的 hs_a 节点。默认先查股票总数，再按 symbol 升序每页取 100 条并按六位 code 去重。
`max_pages` 为正整数时限制页数，用于诊断；None 表示获取全部。
页间间隔 1 秒；单页最多尝试两次；HTTP 456 或连续失败停止并返回已拿到的数据。
重复页、提前空页及无法读取总数均不会被声明为完整数据。

| 字段 | 含义 / 单位 |
| --- | --- |
| code / symbol / name | 六位代码 / 带交易所前缀代码 / 名称 |
| price / open / high / low / pre_close / change | 元 |
| pct_change / turnover | 百分数 |
| pe / pb | per 映射的市盈率 / 市净率 |
| volume / amount | 股 / 元 |
| total_mv / circ_mv | 万元（保留新浪原生单位） |
| total_mv_yi / circ_mv_yi | 亿元，原值除以 1e4 |
| amount_yi | 亿元，amount 除以 1e8 |

数据源不提供 ROE、PS、volume_ratio。

```python
stocks = ds.get_realtime_all()
ds.require_complete_market(stocks)
print(stocks.attrs)
# complete: 是否与总数相符；expected_count: 总数（不可知时为 None）
# pages: 成功返回的页数；incomplete_reason: 不完整原因
```

`screener` 和 `daily_update.py` 均拒绝不完整数据；screener 只缓存完整行情 300 秒。
**筛选器的 total_mv/circ_mv 条件为亿元，与本数据源的万元字段不同。**
实时市场会发生变动，分页总数核对并不表示各页是同一时刻的原子快照。

## get_kline(code, days=60, adjust="qfq")

腾讯优先，异常或空结果时尝试 akshare stock_zh_a_hist。
返回 `date/open/close/high/low/volume`，akshare 还可能带 `amount` 等字段。
日期为 datetime，价格为数值，volume 统一从手转换为股，amount 为元。
adjust 支持腾讯/akshare 提供的 qfq、hfq 或空字符串（不复权）。

## 其他接口

- `get_index_realtime()`：主要指数，akshare 原生 DataFrame。
- `get_index_kline(symbol, days=60)`：指数日 K 线。
- `get_stock_info(code)`：股票基本信息字典，akshare 原生字段。
- `get_news(code)`：新闻 DataFrame，akshare 原生字段。

这些兼容接口的字段沿用 akshare；失败返回空结果。
`standardize_quote` 被单股 fallback 入口调用，仅补充已有金额/市值的亿元版本，不伪造缺失数据。

## 网络与健康检查

导入不修改 requests.get/post；默认校验证书并遵循环境代理、调用方参数。
新浪单股请求附 Referer。代码通过 market_for_code 集中路由，北交所含 920xxx。
运行 `python main.py healthcheck` 查看各源状态；全市场仅在 complete=True 时显示成功，并显示实际数/预期数。
