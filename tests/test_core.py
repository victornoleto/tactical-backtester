import numpy as np
import pandas as pd
import pytest

from tbt import indicators as ind
from tbt import load_prices
from tbt.engine import backtest, run
from tbt.strategy import STRATEGIES, BuyHold, SMARegime, leverage_to_weights


@pytest.fixture(scope="module")
def prices():
    return load_prices()


def _s(vals):
    return pd.Series(vals, index=pd.date_range("2020-01-01", periods=len(vals), freq="B"), dtype=float)


# ------------------------------------------------------------ indicators
def test_sma_ema():
    s = _s([1, 2, 3, 4, 5])
    assert ind.sma(s, 3).tolist()[2:] == [2, 3, 4]
    e = ind.ema(s, 3)  # alpha = 0.5
    assert np.isnan(e.iloc[1]) and e.iloc[2] == pytest.approx(2.25)  # 1 -> 1.5 -> 2.25


def test_rsi_bounds_and_extremes():
    up = _s(np.arange(1, 40))
    assert ind.rsi(up, 14).iloc[-1] == pytest.approx(100)
    dn = _s(np.arange(40, 1, -1))
    assert ind.rsi(dn, 14).iloc[-1] == pytest.approx(0)
    rnd = _s(100 + np.random.default_rng(0).normal(0, 1, 500).cumsum())
    r = ind.rsi(rnd, 14).dropna()
    assert r.between(0, 100).all()


def test_rsi_matches_explicit_wilder_recursion():
    s = _s(100 + np.random.default_rng(1).normal(0, 1, 300).cumsum())
    n = 14
    d = s.diff().to_numpy()[1:]
    g, l = np.clip(d, 0, None), np.clip(-d, 0, None)
    ag, al = g[0], l[0]
    for i in range(1, len(d)):
        ag = ag + (g[i] - ag) / n
        al = al + (l[i] - al) / n
    expected = 100 - 100 / (1 + ag / al)
    assert ind.rsi(s, n).iloc[-1] == pytest.approx(expected, rel=1e-9)


def test_donchian_excludes_today():
    s = _s([1, 2, 3, 10])
    assert ind.donchian(s, 3)["upper"].iloc[-1] == 3


def test_hysteresis_and_max_hold():
    en = _s([0, 1, 0, 0, 0, 1, 0]).astype(bool)
    ex = _s([0, 0, 0, 1, 0, 0, 0]).astype(bool)
    assert ind.hysteresis(en, ex).tolist() == [0, 1, 1, 0, 0, 1, 1]
    assert ind.hysteresis(en, ex, max_hold=1).tolist() == [0, 1, 0, 0, 0, 1, 0]


def test_leverage_to_weights():
    w = leverage_to_weights(_s([0, 1, 1.5, 2, 2.5, 3]))
    assert w.sum(axis=1).tolist() == pytest.approx([0, 1, 1, 1, 1, 1])
    assert w.iloc[2].tolist() == pytest.approx([0.5, 0.5, 0])
    assert w.iloc[4].tolist() == pytest.approx([0, 0.5, 0.5])


# ------------------------------------------------------------ engine
@pytest.mark.parametrize("asset,cagr,mdd", [("QQQ", 14.3567, -82.9711), ("QLD", 16.6542, -98.8877),
                                            ("TQQQ", 12.2010, -99.9788)])
def test_buyhold_matches_testfolio(prices, asset, cagr, mdd):
    s = run(BuyHold(asset=asset), prices, cost_bps=0).stats()
    assert s["cagr"] * 100 == pytest.approx(cagr, abs=0.01)
    assert s["max_dd"] * 100 == pytest.approx(mdd, abs=0.01)


def test_no_lookahead(prices):
    # "Oracle": being long only on the days when TOMORROW's return is positive would be absurd;
    # using TODAY's return (known at the close) must give an ordinary result.
    r = prices["QQQ"].pct_change()
    w_today = pd.DataFrame({"QQQ": (r > 0).astype(float)})
    s = backtest(prices, w_today, cost_bps=0).stats()
    assert s["cagr"] < 0.5
    w_peek = pd.DataFrame({"QQQ": (r.shift(-1) > 0).astype(float)})
    assert backtest(prices, w_peek, cost_bps=0).stats()["cagr"] > 1  # the engine does not hide the leak


def test_costs_reduce_return(prices):
    st = SMARegime(n=50)
    c0 = run(st, prices, cost_bps=0).stats()["cagr"]
    c20 = run(st, prices, cost_bps=20).stats()["cagr"]
    assert c20 < c0


def test_delay_shifts_execution(prices):
    st = SMARegime(n=200)
    r1, r2 = run(st, prices, delay=1), run(st, prices, delay=2)
    first1 = r1.turnover[r1.turnover > 0].index[0]
    first2 = r2.turnover[r2.turnover > 0].index[0]
    assert prices.index.get_loc(first2) == prices.index.get_loc(first1) + 1


def test_cash_rate(prices):
    w = pd.DataFrame({"QQQ": 0.0}, index=prices.index)
    s = backtest(prices, w, cash_rate=0.03, cost_bps=0).stats()
    assert s["cagr"] == pytest.approx(0.03, abs=0.002)


def test_weights_drift_without_rebalance(prices):
    w = pd.DataFrame({"QQQ": 0.5, "TQQQ": 0.5}, index=prices.index)
    res = backtest(prices, w, cost_bps=0, start="2020-01-01", end="2020-12-31")
    assert res.turnover.iloc[1:].sum() == 0
    assert res.weights["TQQQ"].iloc[-1] != pytest.approx(0.5, abs=0.01)


@pytest.mark.parametrize("key", list(STRATEGIES))
def test_all_strategies_run(prices, key):
    s = run(STRATEGIES[key](), prices).stats()
    assert np.isfinite(s["cagr"])
