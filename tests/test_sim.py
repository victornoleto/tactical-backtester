import numpy as np
import pandas as pd
import pytest

from tbt.engine import backtest
from tbt.sim import simulate


def _frame(vals, start="2020-12-28"):
    idx = pd.bdate_range(start, periods=len(vals))
    return pd.DataFrame({"A": vals}, index=idx, dtype=float)


def test_close_mode_matches_engine():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2015-01-01", periods=1500)
    px = pd.DataFrame(100 * np.exp(rng.normal(0, 0.01, (1500, 2)).cumsum(0)), idx, ["A", "B"])
    sig = (px["A"] > px["A"].rolling(50).mean()).astype(float)
    w = pd.DataFrame({"A": sig, "B": 1 - sig})
    e = backtest(px, w, cost_bps=5).stats()["cagr"]
    s = simulate(w, px, px, exec="close", cost_bps=5).stats("gross")["cagr"]
    assert s == pytest.approx(e, abs=1e-4)


def test_next_open_uses_next_day_open():
    # close rises 10% on day 1, but the order decided on day 0 only fills at the open of day 1 (=110)
    c = _frame([100, 110, 121, 121])
    o = _frame([100, 110, 115, 121])
    w = pd.DataFrame({"A": [1.0, 1.0, 1.0, 1.0]}, index=c.index)
    r = simulate(w, o, c, exec="next_open", cost_bps=0, tax_rate=0)
    eq = r.gross.equity
    assert eq.iloc[0] == 10_000 and eq.iloc[1] == 10_000  # buys at the open of day 1 at 110, closes 110
    assert eq.iloc[2] == pytest.approx(10_000 * 121 / 110)


def test_tax_yearly_no_carryforward():
    # 2020: buys 100, sells 150 (+5000). 2021: buys 150, sells 100 (-loss, does not carry over).
    dates = pd.to_datetime(["2020-12-28", "2020-12-29", "2020-12-30", "2021-01-04", "2021-01-05", "2021-01-06"])
    c = pd.DataFrame({"A": [100, 150, 150, 150, 100, 100]}, index=dates, dtype=float)
    w = pd.DataFrame({"A": [1, 0, 0, 1, 0, 0]}, index=dates, dtype=float)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15)
    tx = r.net.taxes.set_index("year")
    assert tx.loc[2020, "realized"] == pytest.approx(5000)
    assert tx.loc[2020, "tax"] == pytest.approx(750)
    assert tx.loc[2021, "realized"] < 0 and tx.loc[2021, "tax"] == 0
    # equity: 15000 - 750 (paid on 2021-01-04) = 14250 -> loses 1/3 -> 9500
    assert r.net.equity.iloc[-1] == pytest.approx(14250 * 100 / 150)
    assert r.gross.equity.iloc[-1] == pytest.approx(10_000)


def test_average_cost_partial():
    dates = pd.bdate_range("2021-03-01", periods=4)
    c = pd.DataFrame({"A": [100, 200, 200, 200]}, index=dates, dtype=float)
    # 50% in A at 100, then 100% in A at 200, then sells half
    w = pd.DataFrame({"A": [0.5, 1.0, 0.5, 0.5]}, index=dates, dtype=float)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15)
    led = r.net.ledger
    sell = led[led.side == "SELL"].iloc[0]
    # 50 shares at 100 + 25 shares at 200 -> average cost 133.33
    assert sell["pnl"] == pytest.approx(sell["qty"] * (200 - 10_000 / 75))


def test_liquidation_includes_unrealized_tax():
    c = _frame([100, 200, 200])
    w = pd.DataFrame({"A": [1.0, 1.0, 1.0]}, index=c.index)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15)
    assert r.net.liquidation_after_tax == pytest.approx(20_000 - 0.15 * 10_000)
