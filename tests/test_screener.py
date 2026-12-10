import importlib.util
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def market_frame():
    df = pd.DataFrame({
        "code": ["000001", "000002", "000003", "000004"],
        "symbol": ["sz000001", "sz000002", "sz000003", "sz000004"],
        "name": ["盈利股", "亏损股", "小盘股", "ST测试"],
        "pe": [15., -5., 25., 10.], "pb": [1., 1., 3., 1.],
        "pct_change": [1., 2., 3., 4.], "price": [10., 20., 30., 40.],
        "total_mv": [600000., 600000., 300000., 600000.],
        "circ_mv": [300000.] * 4,
        "total_mv_yi": [60., 60., 30., 60.], "circ_mv_yi": [30.] * 4,
    })
    df.attrs.update(complete=True, expected_count=4)
    return df


def test_full_market_cached_then_filtered_without_unit_drift(screener, monkeypatch):
    calls = []
    def fetch(**kwargs):
        calls.append(kwargs)
        return market_frame()
    monkeypatch.setattr(screener, "get_realtime_all", fetch)
    first = screener.get_stock_metrics(["sz000001"])
    second = screener.get_stock_metrics(["000003"])
    assert calls == [{"max_pages": None}]
    assert first["total_mv"].tolist() == [60]
    assert second["total_mv"].tolist() == [30]
    cached = screener._cache.cache_get(screener.MARKET_CACHE_KEY)
    assert cached["total_mv"].tolist() == [600000, 600000, 300000, 600000]
    assert len(cached) == 4  # 缓存保留完整市场，不缓存股票池/ST过滤结果


def test_partial_data_rejected_and_not_cached(screener, monkeypatch):
    df = market_frame()
    df.attrs["complete"] = False
    monkeypatch.setattr(screener, "get_realtime_all", lambda **kwargs: df)
    with pytest.raises(RuntimeError, match="不完整"):
        screener.screen(where="pe<20")
    assert screener._cache.cache_get(screener.MARKET_CACHE_KEY) is None


def test_market_cache_expires_after_300_seconds(screener, monkeypatch):
    now = [1000.]
    calls = []
    monkeypatch.setattr(screener._cache.time, "time", lambda: now[0])
    def fetch(**kwargs):
        calls.append(kwargs)
        return market_frame()
    monkeypatch.setattr(screener, "get_realtime_all", fetch)
    screener.get_stock_metrics()
    now[0] += 299
    screener.get_stock_metrics()
    assert len(calls) == 1
    now[0] += 2
    screener.get_stock_metrics()
    assert len(calls) == 2


def test_value_strategy_excludes_losses_and_uses_yi(screener, monkeypatch):
    monkeypatch.setattr(screener, "get_realtime_all", lambda **kwargs: market_frame())
    result = screener.screen(**{k: screener.BUILTIN_STRATEGIES["value"][k] for k in ("where", "sort")})
    assert result["code"].tolist() == ["000001"]
    result = screener.screen(where=screener.BUILTIN_STRATEGIES["small_cap"]["where"])
    assert set(result["code"]) == {"000001", "000002", "000003"}


@pytest.mark.parametrize("expr", ["roe>15", "ps<2", "volume_ratio>1", "pe between 10,30",
                                  "price.__class__", "__import__('os')", "[x for x in code]"])
def test_unsupported_fields_and_expressions_fail_before_network(screener, monkeypatch, expr):
    def unexpected(*a, **kw):
        pytest.fail("无效条件不应发起请求")
    monkeypatch.setattr(screener, "get_stock_metrics", unexpected)
    with pytest.raises(ValueError):
        screener.screen(where=expr)


def test_supported_string_numeric_boolean_conditions(screener):
    row = pd.Series(dict(code="000001", name="平安银行", pe=12., pb=1.))
    assert screener.safe_eval_condition(row, "0<pe<20 and pb<2")
    assert screener.safe_eval_condition(row, "code in ['000001','600519'] and name=='平安银行'")
    assert not screener.safe_eval_condition(row, "pe>20 or pb>3")


def test_sort_alone_computes_change_metrics(screener, monkeypatch):
    monkeypatch.setattr(screener, "get_stock_metrics", lambda scope: market_frame().iloc[:2].copy())
    monkeypatch.setattr(screener, "calc_change_metrics", lambda codes, days: {
        "change_5d": {"000001": 5, "000002": 1}, "change_20d": {"000001": 10, "000002": 2},
    })
    assert screener.screen(where="price>0", sort="change_5d")["code"].tolist() == ["000002", "000001"]


def test_signals_scan_beyond_500_and_fetch_once_per_stock(screener, technical, monkeypatch):
    frame = pd.DataFrame({"code": [f"{i:06}" for i in range(1, 502)], "name": ["测试"] * 501})
    monkeypatch.setattr(screener, "get_stock_metrics", lambda scope: frame)
    calls = []
    def fetch(code, fetch_fn, days):
        calls.append(code)
        return pd.DataFrame({"close": [10]})
    monkeypatch.setattr(screener, "kline_get_or_fetch", fetch)
    monkeypatch.setattr(technical, "check_signal_for_code", lambda code, signal, **kw: code == "000501")
    result = screener.screen(signals=["above_ma20", "macd_golden"])
    assert result["code"].tolist() == ["000501"]
    assert len(calls) == 501


def load_daily():
    spec = importlib.util.spec_from_file_location("daily_update_test", ROOT / "daily_update.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_daily_update_uses_full_market_and_code_column(monkeypatch):
    daily = load_daily()
    calls = []
    def fetch(**kwargs):
        calls.append(kwargs)
        return market_frame()[["symbol", "code"]]
    monkeypatch.setattr(daily, "get_realtime_all", fetch)
    assert daily.get_all_codes() == ["000001", "000002", "000003", "000004"]
    assert calls == [{"max_pages": None}]
    df = market_frame()
    df.attrs["complete"] = False
    monkeypatch.setattr(daily, "get_realtime_all", lambda **kwargs: df)
    with pytest.raises(RuntimeError, match="不完整"):
        daily.get_all_codes()


def test_daily_update_does_not_count_failed_save_as_success(monkeypatch):
    daily = load_daily()
    monkeypatch.setattr(daily, "get_kline", lambda *a, **kw: pd.DataFrame({"close": [10]}))
    monkeypatch.setattr(daily, "kline_save", lambda *a, **kw: False)
    assert daily.update_one("000001") is False


@pytest.mark.parametrize("script", ["daily_update.py", "skills/05-quant/screener/main.py"])
def test_cli_can_start_outside_repository(tmp_path, script):
    result = subprocess.run([sys.executable, str(ROOT / script), "--help"], cwd=tmp_path,
                            capture_output=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert b"usage:" in result.stdout


def test_growth_is_explicitly_unavailable(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / "skills/05-quant/screener/main.py"),
                             "screen", "--strategy", "growth"], cwd=tmp_path,
                            capture_output=True, timeout=20)
    assert result.returncode != 0
    assert b"ROE" in result.stderr
