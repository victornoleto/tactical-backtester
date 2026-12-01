"""tbt/engine.py × tbt/sim.py: consistency, negative weights, sum > 1, delay, empty portfolio.

    python -m audit.sim.check_engine_vs_sim
"""
from audit.infra._common import h, np, pd, report

from tbt.engine import backtest
from tbt.sim import simulate

with report("check_engine_vs_sim"):
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2015-01-01", periods=1500)
    px = pd.DataFrame(100 * np.exp(rng.normal(0.0003, 0.01, (1500, 3)).cumsum(0)), idx, list("ABC"))

    h("1. Continuous weights (change every day): engine × sim in close mode")
    w = pd.DataFrame(rng.dirichlet(np.ones(3), 1500), idx, list("ABC")).rolling(10).mean().fillna(1 / 3)
    e = backtest(px, w, cost_bps=5).stats()
    s0 = simulate(w, px, px, exec="close", cost_bps=5, min_change=1e-9, tax_rate=0).stats("gross")
    s5 = simulate(w, px, px, exec="close", cost_bps=5, tax_rate=0).stats("gross")
    print(f"engine CAGR {e['cagr']:.4%} · sim min_change=1e-9 {s0['cagr']:.4%} · sim default (min_change=0.05) {s5['cagr']:.4%}")
    print(f"turnover/year: engine {e['turnover_yr']:.1f} · sim 1e-9 {s0['turnover_yr']:.1f} · sim default {s5['turnover_yr']:.1f}")
    print("=> equal when min_change is turned off. The project's test (tests/test_sim.py:14) only covers 0/1 weights,")
    print("   a case in which min_change does not act. With continuous weights the 0.05 default changes the turnover and the result.")
    assert abs(e["cagr"] - s0["cagr"]) < 2e-4

    h("2. engine delay × sim next_open (with open = previous day's close, they must match delay=1)")
    sig = (px["A"] > px["A"].rolling(50).mean()).astype(float)
    wb = pd.DataFrame({"A": sig, "B": 1 - sig})
    op = px.shift(1).bfill()                      # open of t = close of t-1: executing at the open of t+1 = executing at the close of t
    a = backtest(px, wb, cost_bps=5, delay=1).stats()["cagr"]
    b = simulate(wb, op, px, exec="next_open", cost_bps=5, tax_rate=0).stats("gross")["cagr"]
    c2 = backtest(px, wb, cost_bps=5, delay=2).stats()["cagr"]
    c3 = simulate(wb.shift(1).fillna(0), px, px, exec="close", cost_bps=5, tax_rate=0).stats("gross")["cagr"]
    print(f"delay=1 {a:.4%} × next_open with open=previous close {b:.4%} · delay=2 {c2:.4%} × sim close with lagged weights {c3:.4%}")

    h("3. Negative weights (short selling): the engine accepts, the sim silently ignores")
    ws = pd.DataFrame({"A": 1.0, "B": -0.5}, index=idx)
    e = backtest(px, ws, cost_bps=0)
    s = simulate(ws, px, px, exec="close", cost_bps=0, tax_rate=0)
    print(f"engine: final weight in B {e.weights['B'].iloc[-1]:+.2f} · CAGR {e.stats()['cagr']:.2%}")
    print(f"sim   : final weight in B {s.gross.weights['B'].iloc[-1]:+.2f} · CAGR {s.stats('gross')['cagr']:.2%} · "
          f"orders in B: {int((s.gross.ledger.ticker == 'B').sum())} (total quantity {s.gross.ledger.loc[s.gross.ledger.ticker == 'B', 'qty'].sum():.1f})")
    print("=> tbt/sim.py:131 limits the sale to the shares held: the negative target becomes 'sell 0 shares' and the book gains")
    print("   an order of zero quantity. No symphony generates a negative weight; it is a latent defect.")

    h("4. Sum of weights > 1: the sim leaves cash negative at zero cost (free leverage)")
    wl = pd.DataFrame({"A": 1.0, "B": 0.5}, index=idx)
    s = simulate(wl, px, px, exec="close", cost_bps=0, tax_rate=0)
    print(f"mean cash {s.gross.weights['CASH'].mean():+.2f} of equity, no interest; the engine charges `cash_rate` (default 0) on the negative balance.")
    print("=> also latent: the interpreter always returns weights that sum to <= 1.")

    h("5. Portfolio with no assets (target always zero): simulate() breaks")
    try:
        simulate(pd.DataFrame({"A": 0.0}, index=idx), px, px, exec="close")
        print("ran")
    except Exception as ex:  # noqa: BLE001
        print(f"{type(ex).__name__}: {ex}")
        print("=> tbt/sim.py:203 drops all-zero columns; with k = 0, np.abs(...).max() on line 95 raises ValueError.")
        print("   A rule that never invests should return a constant curve, not an exception.")
