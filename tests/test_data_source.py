import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import requests


class Response:
    def __init__(self, data=None, status=200, text=""):
        self.data, self.status_code, self.text = data, status, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)

    def json(self):
        return self.data


def quote_row(index):
    return dict(code=f"{index:06}", symbol=f"sz{index:06}", name="测试股",
                trade="10", settlement="9", pricechange="1", changepercent="11.11",
                per="12.5", pb="1.5", mktcap="600000", nmc="300000",
                volume="12300", amount="100000000", turnoverratio="2.5")


def mock_market(monkeypatch, ds, total, pages):
    calls = []

    def get(url, params=None, **kwargs):
        calls.append((url, params))
        if url.endswith("getHQNodeStockCount"):
            return Response(str(total))
        page = params["page"]
        assert params["num"] == 100
        assert (params["sort"], params["asc"]) == ("symbol", 1)
        return pages(page)

    monkeypatch.setattr(requests, "get", get)
    return calls


def test_import_keeps_requests_and_process_streams_unchanged():
    path = Path(__file__).resolve().parents[1] / "skills/01-infra/astock-data-source/main.py"
    before = requests.get, requests.post, sys.stdout, sys.stderr
    spec = importlib.util.spec_from_file_location("isolated_data_source", path)
    spec.loader.exec_module(importlib.util.module_from_spec(spec))
    assert before == (requests.get, requests.post, sys.stdout, sys.stderr)


def test_requests_preserve_tls_proxy_and_positional_arguments(ds, monkeypatch):
    sent = []

    def send(adapter, request, **kwargs):
        sent.append((request, kwargs))
        response = requests.Response()
        response.status_code, response._content, response.url = 200, b"{}", request.url
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9009")
    monkeypatch.setenv("NO_PROXY", "")
    requests.get("https://example.invalid", {"a": 1})
    assert sent[-1][1]["verify"] is True
    assert sent[-1][1]["proxies"]["https"] == "http://127.0.0.1:9009"
    assert "a=1" in sent[-1][0].url
    requests.post("https://example.invalid", "a=1", verify=True,
                  proxies={"https": "http://custom.invalid:80"})
    assert sent[-1][0].body == "a=1"
    assert sent[-1][1]["verify"] is True
    assert sent[-1][1]["proxies"]["https"] == "http://custom.invalid:80"
    requests.get("https://example.invalid", verify=False)
    assert sent[-1][1]["verify"] is False


def test_full_market_paginates_and_normalizes_fields(ds, monkeypatch):
    calls = mock_market(monkeypatch, ds, 205, lambda p: Response(
        [quote_row(i) for i in range((p - 1) * 100 + 1, min(p * 100, 205) + 1)]
    ))
    df = ds.get_realtime_all()
    assert len(calls) == 4
    assert len(df) == df["code"].nunique() == 205
    assert df.attrs["complete"] is True
    assert df.attrs["expected_count"] == 205
    assert df.loc[0, "code"] == "000001"
    assert df.loc[0, "pe"] == 12.5
    assert df.loc[0, "change"] == 1
    assert df.loc[0, "total_mv"] == 600000  # 万元
    assert df.loc[0, "total_mv_yi"] == 60
    assert df.loc[0, "circ_mv_yi"] == 30
    assert df.loc[0, "amount_yi"] == 1
    assert df.loc[0, "volume"] == 12300  # 股


@pytest.mark.parametrize("failure,expected_requests", [(456, 1), (500, 2)])
def test_pagination_stops_with_partial_metadata(ds, monkeypatch, failure, expected_requests):
    calls = mock_market(monkeypatch, ds, 205, lambda p: Response(
        [quote_row(i) for i in range(1, 101)] if p == 1 else None,
        status=200 if p == 1 else failure,
    ))
    df = ds.get_realtime_all()
    assert len(df) == 100
    assert df.attrs["complete"] is False
    assert len(calls) == 2 + expected_requests
    with pytest.raises(RuntimeError, match="不完整"):
        ds.require_complete_market(df)


def test_capped_or_repeated_pages_never_count_as_full_market(ds, monkeypatch):
    mock_market(monkeypatch, ds, 205, lambda p: Response([quote_row(i) for i in range(1, 101)]))
    capped = ds.get_realtime_all(max_pages=1)
    repeated = ds.get_realtime_all()
    assert len(capped) == len(repeated) == 100
    assert not capped.attrs["complete"] and not repeated.attrs["complete"]


def test_unknown_count_never_claims_completeness(ds, monkeypatch):
    def get(url, **kwargs):
        if url.endswith("getHQNodeStockCount"):
            raise requests.Timeout("count unavailable")
        return Response([quote_row(1)])
    monkeypatch.setattr(requests, "get", get)
    df = ds.get_realtime_all()
    assert len(df) == 1
    assert df.attrs["expected_count"] is None
    assert df.attrs["complete"] is False


def test_transient_page_failure_retries_then_completes(ds, monkeypatch):
    attempts = []
    def pages(page):
        attempts.append(page)
        return Response(status=500) if len(attempts) == 1 else Response([quote_row(1)])
    mock_market(monkeypatch, ds, 1, pages)
    assert ds.get_realtime_all().attrs["complete"] is True
    assert attempts == [1, 1]


@pytest.mark.parametrize("code,market", [("920000", "bj"), ("830799", "bj"), ("430047", "bj"),
                                         ("600519", "sh"), ("900901", "sh"), ("000001", "sz")])
def test_market_routing(ds, code, market):
    assert ds.market_for_code(code) == market
    assert ds.normalize_code(market + code) == code


def test_provider_volume_units_referer_and_beijing_routes(ds, monkeypatch):
    calls = []
    def get(url, **kwargs):
        calls.append((url, kwargs))
        if "ifzq" in url:
            assert "bj920000" in url
            return Response({"code": 0, "data": {"bj920000": {
                "qfqday": [["2026-12-09", "9", "9", "10", "8", "123"],
                           ["2026-12-10", "10", "10", "11", "9", "123"]]
            }}})
        if "sinajs" in url:
            assert "bj920000" in url
            assert kwargs["headers"]["Referer"] == "https://finance.sina.com.cn/"
            fields = ["测试", "10", "9", "10", "11", "9", "0", "0", "12300", "100000"] + ["0"] * 22
            return Response(text='var hq_str_bj920000="' + ",".join(fields) + '";')
        assert kwargs["params"]["secid"] == "0.920000"
        return Response({"data": {"f43": 1000, "f44": 1100, "f45": 900, "f46": 1000,
                                  "f47": 123, "f48": 100000, "f60": 900}})
    monkeypatch.setattr(requests, "get", get)
    for fetch in (ds._get_quote_ifzq, ds._get_quote_sina, ds._get_quote_eastmoney):
        assert fetch("920000")["volume"] == 12300
    assert ds.get_kline_ifzq("bj920000")["volume"].iloc[-1] == 12300
    assert all("proxies" not in kwargs and "verify" not in kwargs for _, kwargs in calls)


def test_quote_standardization_does_not_invent_missing_financials(ds, monkeypatch):
    monkeypatch.setattr(ds, "SOURCE_FUNCS", [("ifzq_gtimg", lambda _: {"price": 10, "amount": 1e8})])
    quote = ds.get_realtime_quote("sz000001")
    assert quote["amount_yi"] == 1
    assert "total_mv" not in quote and "pe" not in quote


def test_empty_tencent_kline_falls_back_and_normalizes_akshare(ds, monkeypatch):
    monkeypatch.setattr(ds, "get_kline_ifzq", lambda *a: pd.DataFrame())
    def hist(**kwargs):
        assert kwargs["symbol"] == "000001"
        return pd.DataFrame({"日期": ["2026-12-10"], "开盘": ["10"], "收盘": ["11"],
                             "最高": ["12"], "最低": ["9"], "成交量": ["123"], "成交额": ["1000"]})
    monkeypatch.setitem(sys.modules, "akshare", SimpleNamespace(stock_zh_a_hist=hist))
    df = ds.get_kline("sz000001")
    assert df["volume"].iloc[0] == 12300
    assert df["close"].iloc[0] == 11
    assert pd.api.types.is_datetime64_any_dtype(df["date"])


def test_healthcheck_does_not_report_partial_market_success(ds, monkeypatch, capsys):
    df = pd.DataFrame([quote_row(1)])
    df.attrs.update(complete=False, expected_count=5582)
    monkeypatch.setattr(ds, "SOURCE_FUNCS", [])
    monkeypatch.setattr(ds, "get_realtime_all", lambda: df)
    monkeypatch.setattr(sys, "argv", ["main.py", "healthcheck"])
    ds.main()
    output = capsys.readouterr().out
    assert "❌ sina 全市场: 1/5582" in output
