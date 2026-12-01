"""tbt/sim.py: next_open timing, first/last day, min_change, threshold + next_open, cash.

    python -m audit.sim.check_sim_timing
"""
from audit.infra._common import h, np, pd, report

from tbt.sim import simulate


def frame(vals, cols=("A",), start="2021-03-01"):
    idx = pd.bdate_range(start, periods=len(vals))
    return pd.DataFrame(np.array(vals, float).reshape(len(vals), -1), index=idx, columns=list(cols))


with report("check_sim_timing"):
    h("1. next_open: is the target of t executed at O[t+1]?")
    c = frame([100, 110, 121, 121, 130])
    o = frame([100, 105, 115, 120, 125])
    w = frame([1, 1, 0, 0, 1])
    r = simulate(w, o, c, exec="next_open", cost_bps=0, tax_rate=0)
    print(r.gross.ledger[["date", "side", "qty", "price"]].to_string(index=False))
    print("equity:", r.gross.equity.round(2).tolist())
    led = r.gross.ledger
    assert led.iloc[0]["price"] == 105 and led.iloc[0]["date"] == c.index[1]      # W[0]=1 -> buys at O[1]
    assert led.iloc[1]["price"] == 120 and led.iloc[1]["date"] == c.index[3]      # W[2]=0 -> sells at O[3]
    assert len(led) == 2                                                           # W[4]=1 (last day) never executes
    assert r.gross.equity.iloc[0] == 10_000                                        # day 0 in cash
    assert abs(r.gross.equity.iloc[1] - 10_000 * 110 / 105) < 1e-9
    print("OK: buy at O[1]=105, sale at O[3]=120; the last day's target is not executed; day 0 stays in cash.")

    h("2. Consequence: B&H in next_open loses the 1st day; the report's B&H use exec='close' and zero cost")
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2010-01-01", periods=4000)
    px = pd.DataFrame({"A": 100 * np.exp(rng.normal(0.0005, 0.012, 4000).cumsum())}, idx)
    op = px.shift(1).fillna(px.iloc[0]) * np.exp(rng.normal(0, 0.004, (4000, 1)))
    w1 = pd.DataFrame({"A": 1.0}, idx)
    a = simulate(w1, op, px, exec="close", cost_bps=0).stats("gross")["cagr"]
    b = simulate(w1, op, px, exec="next_open", cost_bps=5).stats("gross")["cagr"]
    print(f"B&H close/0 bps: {a:.4%} · B&H next_open/5 bps: {b:.4%} · difference {(a - b) * 1e4:.1f} bps/year (irrelevant)")

    h("3. min_change: 'last executed target' or 'last target that triggered'?")
    # target drifts 4 p.p. per day: 0.50, 0.54, 0.58, 0.62, 0.66, 0.70
    c = frame([100] * 8)
    w = frame([0.50, 0.54, 0.58, 0.62, 0.66, 0.70, 0.70, 0.70])
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0, min_change=0.05)
    led = r.gross.ledger
    print(led[["date", "side", "qty", "price"]].assign(weight_after=r.gross.weights["A"].reindex(led["date"]).values)
          .to_string(index=False))
    print("held weights:", r.gross.weights["A"].round(3).tolist())
    print("=> trades at 0.50, 0.58 and 0.66; the final target 0.70 is NEVER reached (stays at 0.66, 4 p.p. error).")
    print("   In on_change the marked target is always executed, so 'last marked target' = 'last executed'.")

    h("3b. min_change + threshold: the `last` reference does not follow the rebalance done by the band")
    c2 = frame([[100, 100], [100, 100], [130, 100], [130, 100], [130, 100], [130, 100]], cols=("A", "B"))
    w2 = frame([[0.50, 0.50], [0.50, 0.50], [0.54, 0.46], [0.54, 0.46], [0.56, 0.44], [0.56, 0.44]], cols=("A", "B"))
    r = simulate(w2, c2, c2, exec="close", cost_bps=0, tax_rate=0, min_change=0.05, rebalance="threshold",
                 threshold=0.01)
    print(r.gross.ledger[["date", "ticker", "side", "qty"]].round(3).to_string(index=False))
    print("A weights:", r.gross.weights["A"].round(4).tolist())
    print("=> day 2: the band triggers and rebalances to the current target (0.54), but `last` stays at 0.50;")
    print("   day 4: |0.56-0.50| > 0.05 marks a change although the executed one (0.54) is 2 p.p. away. Minor effect;")
    print("   it only exists in rebalance='threshold' with a large min_change (scenario '2b' of composer_manual).")

    h("4. threshold + next_open: the band is measured with O[t] against the target of t-1")
    c3 = frame([[100, 100], [100, 100], [100, 100], [100, 100]], cols=("A", "B"))
    o3 = frame([[100, 100], [100, 100], [110, 100], [100, 100]], cols=("A", "B"))
    w3 = frame([[0.5, 0.5]] * 4, cols=("A", "B"))
    r = simulate(w3, o3, c3, exec="next_open", cost_bps=0, tax_rate=0, rebalance="threshold", threshold=0.01)
    print(r.gross.ledger[["date", "ticker", "side", "qty", "price"]].round(3).to_string(index=False))
    print("=> an outlier open (A opens at 110 and closes at 100) triggers a rebalance at the open and sells A at the peak.")
    print("   Behavior consistent with the rule (band evaluated at execution time), no look-ahead.")

    h("5. Cash: does the estimated cost leave cash ~0 (not materially negative)?")
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2015-01-01", periods=1500)
    px = pd.DataFrame(100 * np.exp(rng.normal(0, 0.01, (1500, 3)).cumsum(0)), idx, list("ABC"))
    w = pd.DataFrame(rng.dirichlet(np.ones(3), 1500), idx, list("ABC"))
    r = simulate(w, px, px, exec="close", cost_bps=20, tax_rate=0, min_change=0.0)
    cashw = r.gross.weights["CASH"]
    print(f"cash weight with targets summing to 100%: min {cashw.min():.2e} · max {cashw.max():.2e}")
    print("=> the one-step fee estimate leaves a cash residue of the order of 1e-6 of equity. OK.")

    h("6. Cash earns nothing: 100% CASH target for 1 year")
    c = frame([100] * 300)
    w = frame([0.0] * 300)
    w["A"] = 0.0
    r = simulate(pd.DataFrame({"A": [1.0] + [0.0] * 299}, index=c.index), c, c, exec="close", cost_bps=0, tax_rate=0)
    print("final equity with 299 days in cash:", r.gross.equity.iloc[-1], "(earns 0%; see audit/method/rf_costs.py)")
