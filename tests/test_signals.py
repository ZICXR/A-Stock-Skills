import numpy as np
import pandas as pd
import pytest


def kline(close, volume=None):
    close = np.asarray(close, dtype=float)
    return pd.DataFrame({"close": close, "high": close + 0.1, "low": close - 0.1,
                         "volume": np.full(len(close), 100.) if volume is None else volume})


@pytest.mark.parametrize("signal,df,expected", [
    ("above_ma20", kline(range(1, 61)), True),
    ("above_ma60", kline(range(1, 61)), True),
    ("above_ma60", kline(range(60, 0, -1)), False),
    ("ma_cross", kline([10] * 20 + [11]), True),
    ("macd_golden", kline([10] * 35 + [11]), True),
    ("macd_death", kline([10] * 35 + [9]), True),
    ("macd_golden", kline([10] * 35 + [11, 12]), False),  # 金叉只匹配发生当日
    ("volume_break", kline([10] * 6, [100] * 5 + [201]), True),
    ("volume_shrink", kline([10] * 6, [100] * 5 + [49]), True),
    ("volume_break", kline([10] * 6, [0] * 6), False),
    ("rsi_oversold", kline(range(10, 0, -1)), True),
    ("rsi_overbought", kline(range(1, 11)), True),
    ("rsi_overbought", kline([10] * 10), False),
    ("kdj_golden", kline([10] * 12 + [11]), True),
    ("new_high_60", kline([10] * 60 + [11]), True),
    ("new_high_60", kline([10] * 60), False),
    ("above_ma20", kline([10] * 19), False),
    ("limit_up", kline([10, 11]), True),
    ("limit_up", kline([10, 10.99]), False),
])
def test_signal_definitions(technical, signal, df, expected):
    original = df.copy(deep=True)
    assert technical.check_signal_for_code("000001", signal, df=df) is expected
    pd.testing.assert_frame_equal(df, original)


@pytest.mark.parametrize("code,name,close", [("920000", "测试", [10, 13]),
                                             ("300001", "ST测试", [10, 12]),
                                             ("600001", "ST测试", [10, 10.5]),
                                             ("600001", "测试", [10.05, 11.06])])
def test_limit_up_board_rules_and_price_rounding(technical, code, name, close):
    assert technical.check_signal_for_code(code, "limit_up", df=kline(close), name=name)


def test_unknown_or_missing_signal_data(technical):
    with pytest.raises(ValueError):
        technical.check_signal_for_code("000001", "typo", df=kline([10]))
    assert not technical.check_signal_for_code("000001", "above_ma20", df=pd.DataFrame())
    assert not technical.check_signal_for_code("000001", "above_ma20", df=kline([np.nan] * 20))
