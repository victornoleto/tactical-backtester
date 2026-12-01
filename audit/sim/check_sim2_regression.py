"""sim2 with default options must be identical to tbt.sim.simulate (prerequisite for using sim2).

    python -m audit.sim.check_sim2_regression
"""
from audit.infra._common import h, np, panels, pd, report

from tbt.sim import simulate
from audit.infra.sim2 import simulate2
from scripts.robust.robustness import SPECS, Spec


def cmp(a, b, lab):
    worst = 0.0
    for which in ("gross", "net"):
        ra, rb = getattr(a, which), getattr(b, which)
        worst = max(worst, float((ra.equity / rb.equity - 1).abs().max()),
                    abs(ra.liquidation_after_tax / rb.liquidation_after_tax - 1))
        assert len(ra.ledger) == len(rb.ledger), lab
        assert ra.trade_days == rb.trade_days, lab
    tx = float((a.net.taxes["tax"].to_numpy(float) - b.net.taxes["tax"].to_numpy(float)).__abs__().max())
    print(f"{lab:55s} max relative diff. equity/liq = {worst:.2e} ·  max diff. tax = {tx:.2e} ·  "
          f"orders {len(a.net.ledger)}")
    assert worst < 1e-9 and tx < 1e-6, lab


with report("check_sim2_regression"):
    h("sim2 (options off) × tbt.sim.simulate")
    for key in ("blend", "qqq_2007", "pop_bot"):
        spec = Spec(SPECS[key]["ids"])
        C, O = panels(spec.tickers() | {"QQQ", "SPY"})
        W = spec(C)
        st = C.index[260]
        for kw in (dict(exec="next_open"), dict(exec="close", rebalance="threshold", min_change=1e-9),
                   dict(exec="next_open", rebalance="threshold"), dict(exec="next_open", cost_bps=20.0)):
            cmp(simulate(W, O, C, start=st, **kw), simulate2(W, O, C, start=st, **kw), f"{key} {kw}")
    # random continuous weights with NaN prices
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2015-01-01", periods=1500)
    px = pd.DataFrame(100 * np.exp(rng.normal(0, 0.01, (1500, 3)).cumsum(0)), idx, list("ABC"))
    op = px * np.exp(rng.normal(0, 0.003, px.shape))
    w = pd.DataFrame(rng.dirichlet(np.ones(3), 1500), idx, list("ABC")).rolling(5).mean().fillna(1 / 3)
    px.iloc[700:703, 1] = np.nan
    for kw in (dict(exec="next_open"), dict(exec="close", rebalance="threshold", min_change=1e-9)):
        cmp(simulate(w, op, px, **kw), simulate2(w, op, px, **kw), f"random w/ NaN {kw}")
    print("\nOK: sim2 reproduces tbt.sim in all cases")
