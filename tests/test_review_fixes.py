"""Tests covering the bugs and gaps listed in reports/audit.md (sections 2 and 5)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tbt import robust as rb
from tbt.composer import Symphony, composer_backtest_frames
from tbt.engine import backtest
from tbt.intraday import early_close_days
from tbt.sim import IBKR_FIXED, simulate

D = Path(__file__).resolve().parent.parent / "data" / "composer"
OHLC = Path(__file__).resolve().parent.parent / "data" / "ohlc"


def frame(vals, cols=("A",), start="2021-03-01"):
    idx = pd.bdate_range(start, periods=len(vals))
    return pd.DataFrame(vals, index=idx, columns=list(cols), dtype=float)


def random_prices(n=1500, k=3, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2015-01-01", periods=n)
    return pd.DataFrame(100 * np.exp(rng.normal(0.0003, 0.01, (n, k)).cumsum(0)), idx, list("ABC")[:k])


# ---------------------------------------------------------------- simulator
def test_continuous_weights_match_engine_without_min_change():
    px = random_prices()
    rng = np.random.default_rng(1)
    w = pd.DataFrame(rng.dirichlet(np.ones(3), len(px)), px.index, px.columns).rolling(10).mean().fillna(1 / 3)
    e = backtest(px, w, cost_bps=5).stats()
    s0 = simulate(w, px, px, exec="close", cost_bps=5, min_change=1e-9, tax_rate=0).stats("gross")
    s5 = simulate(w, px, px, exec="close", cost_bps=5, tax_rate=0).stats("gross")
    assert s0["cagr"] == pytest.approx(e["cagr"], abs=2e-4)
    assert s5["turnover_yr"] < s0["turnover_yr"]          # the default (5 p.p.) turns over less, by design


def test_missing_close_does_not_zero_the_position():
    c = frame([100, 101, np.nan, 103, 104, 105])
    w = frame([1.0] * 6)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0)
    eq = r.gross.equity
    assert eq.iloc[2] == pytest.approx(10_100)            # valued at the last valid price
    assert r.stats("gross")["max_dd"] > -0.01


def test_never_invested_returns_flat_curve():
    px = random_prices(300, 1)
    r = simulate(pd.DataFrame({"A": 0.0}, index=px.index), px, px, exec="close")
    assert (r.gross.equity == 10_000).all() and (r.net.equity == 10_000).all()
    assert len(r.gross.ledger) == 0 and r.net.liquidation_after_tax == pytest.approx(10_000)


def test_negative_weights_and_leverage_are_rejected():
    px = random_prices(100, 2)
    with pytest.raises(ValueError, match="negative weights"):
        simulate(pd.DataFrame({"A": 1.0, "B": -0.5}, index=px.index), px, px)
    with pytest.raises(ValueError, match="sum of weights"):
        simulate(pd.DataFrame({"A": 1.0, "B": 0.5}, index=px.index), px, px)


def test_tax_paid_with_pro_rata_sale():
    # 100 shares at 100; sells 50 at 150 (+2500 in 2020); rebuys 50 at 150 -> average cost 125.
    # 01/04/2021: tax 375, no cash -> sells 2.5 shares (gain 62.5 goes into 2021). Liquidation: 14,250.
    dates = pd.to_datetime(["2020-12-28", "2020-12-29", "2020-12-30", "2021-01-04", "2021-01-05", "2021-01-06"])
    c = pd.DataFrame({"A": [100, 150, 150, 150, 150, 150]}, index=dates, dtype=float)
    w = pd.DataFrame({"A": [1, 0.5, 1, 1, 1, 1]}, index=dates, dtype=float)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15)
    assert r.net.taxes.set_index("year").loc[2020, "tax"] == pytest.approx(375)
    assert r.net.equity.iloc[-1] == pytest.approx(14_625)
    assert r.net.ledger.iloc[-1]["pnl"] == pytest.approx(62.5)
    assert r.net.liquidation_after_tax == pytest.approx(14_250)


def test_tax_at_year_turn_precedes_pending_order_in_next_open():
    d = pd.to_datetime(["2020-12-28", "2020-12-29", "2020-12-30", "2020-12-31", "2021-01-04", "2021-01-05"])
    c = pd.DataFrame({"A": [100, 100, 150, 150, 150, 150]}, index=d, dtype=float)
    o = pd.DataFrame({"A": [100, 100, 150, 150, 120, 150]}, index=d, dtype=float)
    w = pd.DataFrame({"A": [1, 1, 0.5, 1, 1, 1]}, index=d, dtype=float)
    r = simulate(w, o, c, exec="next_open", cost_bps=0, tax_rate=0.15)
    assert r.net.ledger.iloc[-1]["qty"] == pytest.approx(7125 / 120)     # tax (375) goes out before the rebuy


def test_threshold_with_next_open_uses_execution_day_open():
    c = frame([[100, 100]] * 4, cols=("A", "B"))
    o = frame([[100, 100], [100, 100], [110, 100], [100, 100]], cols=("A", "B"))
    w = frame([[0.5, 0.5]] * 4, cols=("A", "B"))
    r = simulate(w, o, c, exec="next_open", cost_bps=0, tax_rate=0, rebalance="threshold", threshold=0.01)
    led = r.gross.ledger
    day2 = led[led.date == c.index[2]]
    assert set(day2.side) == {"SELL", "BUY"} and day2[day2.ticker == "A"].side.iloc[0] == "SELL"


def test_band_rebalance_updates_min_change_reference():
    # the target drifts from 0.50 to 0.54: the band rebalances to 0.54; then 0.56 is 2 p.p. from the executed one
    c = frame([[100, 100]] * 6, cols=("A", "B"))
    w = frame([[0.50, 0.50], [0.50, 0.50], [0.54, 0.46], [0.54, 0.46], [0.56, 0.44], [0.56, 0.44]], cols=("A", "B"))
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0, min_change=0.05, rebalance="threshold", threshold=0.01)
    days = sorted(set(r.gross.ledger.date))
    assert c.index[2] in days                                   # band triggered
    assert r.gross.weights["A"].iloc[-1] == pytest.approx(0.56) # and the band followed the current target


def test_whole_shares_leave_cash_and_never_overdraw():
    px = frame([[333.0, 77.0]] * 5, cols=("A", "B"))
    w = frame([[0.6, 0.4]] * 5, cols=("A", "B"))
    lots = frame([[1.0, 1.0]] * 5, cols=("A", "B"))
    r = simulate(w, px, px, exec="close", cost_bps=5, tax_rate=0, initial=10_000, lots=lots)
    led = r.gross.ledger
    assert np.allclose(led.qty, led.qty.round())                # whole shares only
    cash = r.gross.weights["CASH"]
    assert cash.min() >= 0 and 0 < cash.iloc[-1] < 333 / 10_000 + 77 / 10_000


def test_minimum_commission_is_charged_per_order():
    px = frame([[100.0, 100.0]] * 3, cols=("A", "B"))
    w = frame([[0.5, 0.5]] * 3, cols=("A", "B"))
    r = simulate(w, px, px, exec="close", cost_bps=0, tax_rate=0, initial=10_000, commission=IBKR_FIXED)
    assert r.gross.commissions == pytest.approx(2.0)            # 2 orders × US$ 1.00
    assert r.gross.equity.iloc[-1] == pytest.approx(9_998.0)


def test_loss_carryforward_option():
    # 2020: loss of 5,000; 2021: profit of 5,000 -> without carry-over pays 750; with carry-over, zero.
    d = pd.to_datetime(["2020-12-28", "2020-12-29", "2020-12-30", "2021-01-04", "2021-01-05", "2022-01-03"])
    c = pd.DataFrame({"A": [100, 50, 50, 50, 100, 100]}, index=d, dtype=float)
    w = pd.DataFrame({"A": [1, 0, 0, 1, 0, 0]}, index=d, dtype=float)
    a = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15)
    b = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15, carry_loss=True)
    assert a.net.taxes.set_index("year").loc[2021, "tax"] == pytest.approx(750)
    assert b.net.taxes.set_index("year").loc[2021, "tax"] == pytest.approx(0)


def test_tax_in_brl_taxes_currency_gain_on_principal():
    # USD price flat, dollar from 5 to 6: gain in reais of 20% on the principal, 15% tax on that.
    d = pd.to_datetime(["2020-12-28", "2020-12-29", "2020-12-30", "2021-01-04"])
    c = pd.DataFrame({"A": [100, 100, 100, 100]}, index=d, dtype=float)
    w = pd.DataFrame({"A": [1, 1, 0, 0]}, index=d, dtype=float)
    fx = pd.Series([5.0, 5.0, 6.0, 6.0], index=d)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15, fx=fx)
    tx = r.net.taxes.set_index("year")
    assert tx.loc[2020, "realized"] == pytest.approx(10_000)    # in BRL: 100 shares × 100 × (6 − 5)
    assert tx.loc[2020, "tax"] == pytest.approx(1_500 / 6)      # paid in USD


def test_trade_map_and_schedule():
    px = frame([[100.0, 50.0]] * 6, cols=("QQQ", "QQQM"))
    w = pd.DataFrame({"QQQ": 1.0}, index=px.index)
    r = simulate(w, px, px, exec="close", cost_bps=0, tax_rate=0, trade_map={"QQQ": "QQQM"})
    assert set(r.gross.ledger.ticker) == {"QQQM"}
    # forced rebalance on one date, even with an unchanged target
    c = frame([[100, 100], [100, 100], [200, 100], [200, 100]], cols=("A", "B"))
    w2 = frame([[0.5, 0.5]] * 4, cols=("A", "B"))
    r2 = simulate(w2, c, c, exec="close", cost_bps=0, tax_rate=0, schedule=[c.index[3]])
    assert c.index[3] in set(r2.gross.ledger.date) and c.index[2] not in set(r2.gross.ledger.date)


# ---------------------------------------------------------------- robustness
class _Hold:
    def __call__(self, C):
        return pd.DataFrame({"QQQ": 1.0}, index=C.index)


def test_synthetic_buy_and_hold_does_not_beat_itself():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2012-01-02", periods=1500)
    c = pd.DataFrame({"QQQ": 100 * np.exp(rng.normal(0.0005, 0.012, 1500).cumsum())}, idx)
    o = c.shift(1).fillna(c.iloc[0]) * np.exp(rng.normal(0, 0.003, (1500, 1)))
    df = rb.synthetic_test(_Hold(), o, c, years=3, n_paths=20, warmup=50, cost_bps=0, seed=1)
    # same year basis: the 100% QQQ "strategy" ties with buy & hold (only loses the 1st day in cash)
    assert (df.cagr - df.bench_cagr).abs().max() < 0.02
    assert (df.cagr > df.bench_cagr + 0.003).mean() < 0.2
    assert (df.bench_cagr_after_tax <= df.bench_cagr + 1e-12).all()


def test_permutation_p_value_is_never_zero():
    px = random_prices(600, 1)
    sig = (px["A"] > px["A"].rolling(20).mean()).astype(float).to_frame("A")
    out = rb.permutation_test(sig, px, px, start=px.index[30], n_perm=20, block=20)
    assert out["p_value_sharpe"] >= 1 / 21 and out["p_value_cagr"] >= 1 / 21


def test_paired_sharpe_test_and_reality_check_on_noise():
    rng = np.random.default_rng(3)
    a, b = rng.normal(0.0004, 0.01, 2000), rng.normal(0.0004, 0.01, 2000)
    t = rb.sharpe_diff_test(pd.Series(a), pd.Series(b), n_boot=300)
    assert 0.02 < t["p_jkm"] < 0.98 and t["ic95"][0] < 0 < t["ic95"][1]
    D_ = rng.normal(0, 0.01, (1000, 50))                    # 50 skill-less strategies
    rc = rb.reality_check(D_, n_boot=300)
    assert rc["rc_p"] > 0.05 and rc["spa_p"] > 0.05


# ---------------------------------------------------------------- interpreter
def _load_panel(tickers):
    return pd.DataFrame({t: pd.read_csv(OHLC / f"{t}.csv", index_col="date", parse_dates=True)["close"]
                         for t in tickers}).sort_index()


@pytest.mark.parametrize("sid", ["LLhJx8LRrg0HkU7B70ce", "wX1peS2PYcI4kzIQavoC"])
def test_interpreter_has_no_lookahead(sid):
    p = D / f"{sid}_symphony.json"
    if not p.exists():
        pytest.skip("symphony missing")
    sym = Symphony.load(p)
    if not all((OHLC / f"{t}.csv").exists() for t in sym.tickers()):
        pytest.skip("OHLC missing")
    C = _load_panel(sym.tickers())
    full = sym.weights(C)
    for cut in (-700, -250, -40, -1):
        d = C.index[cut]
        trunc = Symphony.load(p).weights(C.loc[:d]).iloc[-1]
        assert (trunc.reindex(full.columns, fill_value=0) - full.loc[d]).abs().sum() < 1e-9


def test_full_history_warmup_matches_composer_first_year():
    sid = "4gIHbmDgUzjeIUdfXt9s"        # Beat the Market (since 2002): long SPY indicators, newer hedge
    sp, bp = D / f"{sid}_symphony.json", D / f"{sid}_backtest.json"
    if not (sp.exists() and bp.exists()):
        pytest.skip("data missing")
    sym = Symphony.load(sp)
    if not all((OHLC / f"{t}.csv").exists() for t in sym.tickers()):
        pytest.skip("OHLC missing")
    C = _load_panel(sym.tickers())
    ceq, cw = composer_backtest_frames(bp)
    cw = cw.drop(columns=[c for c in cw if c.startswith("$")])
    year1 = cw.loc[ceq.index[0]: ceq.index[0] + pd.Timedelta(days=365)]

    def match(W):
        common = year1.index.intersection(W.index)
        l1 = (W.reindex(columns=year1.columns, fill_value=0).loc[common] - year1.loc[common]).abs().sum(axis=1)
        return (l1 < 0.05).mean()

    first = C.notna().all(axis=1).idxmax()
    assert match(sym.weights(C)) > 0.97                              # full history of each ticker
    assert match(Symphony.load(sp).weights(C.loc[first:])) < 0.8     # trimmed panel: loses the warm-up


def test_corridor_and_schedule_kwargs():
    band = Symphony({"step": "root", "rebalance": "none", "rebalance-corridor-width": 0.05, "children": []})
    assert band.sim_kwargs("close") == {"rebalance": "threshold", "threshold": 0.05, "min_change": 10.0}
    idx = pd.bdate_range("2024-01-01", "2024-03-31")
    monthly = Symphony({"step": "root", "rebalance": "monthly", "children": []})
    kw = monthly.sim_kwargs("next_open", idx)
    assert list(kw["schedule"]) == [pd.Timestamp("2024-01-01"), pd.Timestamp("2024-02-01"), pd.Timestamp("2024-03-01")]
    daily = Symphony({"step": "root", "rebalance": "daily", "children": []})
    assert daily.sim_kwargs("next_open", idx) == {"rebalance": "on_change"}


def test_early_close_days():
    d = set(early_close_days(2020, 2025).strftime("%Y-%m-%d"))
    assert {"2020-11-27", "2020-12-24", "2023-07-03", "2024-12-24", "2025-11-28"} <= d
    assert "2021-12-24" not in d and "2020-07-03" not in d            # holidays observed on a Friday


def test_perturbation_reaches_windows_in_fn_params():
    cond = {"step": "if-child", "id": "c1", "lhs-fn": "relative-strength-index", "lhs-val": "A",
            "lhs-fn-params": {"window": 21}, "rhs-fn": "relative-strength-index", "rhs-val": "B",
            "rhs-fn-params": {"window": 21}, "comparator": "gt", "is-else-condition?": False,
            "children": [{"step": "asset", "ticker": "A"}]}
    sym = Symphony({"step": "root", "rebalance": "daily", "children": [
        {"step": "if", "id": "i1", "children": [cond, {"step": "if-child", "id": "c2", "is-else-condition?": True,
                                                     "children": [{"step": "asset", "ticker": "B"}]}]}]})
    rng = np.random.default_rng(0)
    seen = {rb.perturb_overrides(sym, rng)["c1"].get("lhs-window-days") for _ in range(30)}
    assert len(seen) > 3 and None not in seen
