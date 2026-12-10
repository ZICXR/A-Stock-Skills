---
name: astock-data-source
description: 获取 A 股单股行情、分页全市场行情、日 K 线、指数、股票基本信息和新闻。供其他 A 股分析技能调用；单股行情依次尝试腾讯、新浪、东方财富，K 线使用腾讯和 akshare 备用源。
---

# A 股数据源

## 命令行

在本 Skill 目录运行，或传入 main.py 的绝对路径：

```bash
python main.py get-realtime --code 000001
python main.py get-realtime-all
python main.py get-realtime-all --max-pages 1  # 限页诊断，会标记为不完整
python main.py get-kline --code 920000 --days 60
python main.py healthcheck
python main.py --list
```

`healthcheck` 只有在全市场行数与总数一致时显示全市场成功。
全市场按 symbol 升序每页 100 条请求，页间间隔 1 秒；单页最多尝试两次，HTTP 456 立即停止该次分页。
接口失败或限页时保留已获取的数据，调用方必须检查 `df.attrs["complete"]`。

## Python API

从仓库根目录运行（外部脚本需先将仓库根目录加入 sys.path）：

```python
from skills import load_skill

ds = load_skill("01-infra/astock-data-source")
quote = ds.get_realtime("000001")
stocks = ds.get_realtime_all()  # 默认完整分页
ds.require_complete_market(stocks)  # 全市场任务必须核对；缺页抛 RuntimeError
kline = ds.get_kline("920000", days=60)
```

支持六位代码及 `sh/sz/bj` 前缀。北交所 `92/4/8` 开头代码路由到 bj；沪市 900 开头 B 股仍路由到 sh。

## 输出约定

- `volume` 统一为股；`amount` 为元。
- 全市场 `total_mv/circ_mv` 为万元，`total_mv_yi/circ_mv_yi` 为亿元。
- 全市场 `pe` 来自新浪 `per`，`change` 来自 `pricechange`。
- 单股接口仅返回该源实际提供的字段，不用零填充缺失的市值、PE 或成交额。
- `df.attrs` 含 `complete`、`expected_count`、`pages`、`incomplete_reason`。
- 当前单股首选源使用腾讯最新一根日 K 线，可能晚于实时盘口；需要时间敏感行情时应核对数据时间。

模块导入不修改 requests 或标准输出流。所有请求默认保留 TLS 证书校验，遵循调用环境的代理和 CA 配置。
代理问题应通过 `HTTP_PROXY/HTTPS_PROXY/NO_PROXY` 配置，证书链问题可通过 `REQUESTS_CA_BUNDLE` 配置可信 CA。

更多字段与失败行为见 [API.md](references/API.md)，可运行示例见 [EXAMPLES.md](references/EXAMPLES.md)。
数据源可用性依赖网络及服务状态，不承诺固定成功率。
