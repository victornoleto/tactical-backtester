"""Tests of tbt/portfolio.py: long-term core + tactical sleeve with a single annual tax."""
import numpy as np
import pandas as pd
import pytest

from tbt import portfolio as pf
from tbt.sim import simulate


def market(n=1300, seed=1):
    """A, B: strategy assets (A rises strongly); C, D: long-term core."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2016-01-04", periods=n)
    drift = np.array([0.0012, 0.0002, 0.0004, 0.0001])
    C = pd.DataFrame(100 * np.exp((rng.normal(0, 0.01, (n, 4)) + drift).cumsum(0)), idx, list("ABCD"))
    O = C.shift(1).fillna(C.iloc[0]) * (1 + rng.normal(0, 0.002, (n, 4)))
    sig = (C["A"] > C["A"].rolling(20).mean()).astype(float)
    W = pd.DataFrame({"A": sig, "B": 1 - sig})
    return W, O, C


CORE = {"C": 0.7, "D": 0.3}


@pytest.mark.parametrize("mode", ["next_open", "close"])
def test_sleeve_100_matches_single_strategy_simulator(mode):
    W, O, C = market()
    p = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=1.0, exec=mode, initial=10_000.0)
    s = simulate(W, O, C, exec=mode, initial=10_000.0)
    for a, b in ((p.net.equity, s.net.equity), (p.gross.equity, s.gross.equity)):
        assert np.allclose(a.to_numpy(), b.reindex(a.index).to_numpy(), rtol=1e-9)
    assert p.stats("net")["cagr_liq"] == pytest.approx(s.stats("net")["cagr_liq"], abs=1e-9)


def test_sleeve_zero_is_buy_and_hold_and_pays_tax_only_at_the_end():
    W, O, C = market()
    p = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.0, cost_bps=0.0, initial=1000.0)
    bh = 1000.0 * (0.7 * C["C"] / C["C"].iloc[0] + 0.3 * C["D"] / C["D"].iloc[0])
    assert np.allclose(p.net.equity.to_numpy(), bh.to_numpy(), rtol=1e-9)
    assert p.stats("net")["tax_paid"] == 0.0                    # no turnover, no tax along the way
    assert p.net.rebalances == 0
    gain = bh.iloc[-1] - 1000.0
    assert p.net.liquidation_after_tax == pytest.approx(bh.iloc[-1] - 0.15 * gain, rel=1e-9)


def test_never_rebalancing_is_the_sum_of_the_two_sides():
    W, O, C = market()
    p = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.2, policy="never", tax_rate=0.0, initial=1000.0)
    s = simulate(W, O, C, tax_rate=0.0, initial=200.0)
    k = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.0, tax_rate=0.0, initial=800.0)
    assert np.allclose(p.net.equity.to_numpy(), (s.net.equity + k.net.equity).to_numpy(), rtol=1e-9)
    assert p.net.rebalances == 0


def test_annual_rebalance_brings_sleeve_back_and_realizes_gains():
    W, O, C = market()
    nv = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.2, policy="never")
    an = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.2, policy="annual")
    share = an.net.sleeve / an.net.equity
    first = share.groupby(share.index.year).head(1).iloc[1:]      # 1st trading day of each year after the initial one
    assert (first - 0.2).abs().max() < 0.01
    assert an.net.rebalances == len(first)
    assert an.stats("net")["sleeve_max"] < nv.stats("net")["sleeve_max"]
    # selling the appreciated sleeve to buy core neither creates nor destroys value beyond cost and tax
    assert an.gross.transferred > 0
    assert (an.gross.equity >= 0).all() and (an.net.equity <= an.gross.equity * (1 + 1e-9)).all()


def test_band_rebalance_keeps_sleeve_inside_the_band():
    W, O, C = market()
    b = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.2, policy="band", band=0.05)
    share = (b.net.sleeve / b.net.equity).iloc[1:]
    # may break through the band for a day (rebalancing is at the close); never strays far from it
    assert share.max() < 0.2 + 0.05 + 0.03 and share.min() > 0.2 - 0.05 - 0.03
    assert b.net.rebalances >= 1


def test_tax_is_shared_between_sleeve_and_core():
    """Loss realized in the core (sale to rebalance) offsets the strategy's profit in the same year."""
    idx = pd.bdate_range("2021-01-04", periods=300)
    up = np.linspace(100, 200, 300)
    b = np.r_[np.full(150, 100.0), np.linspace(100, 30, 150)]    # B plunges after the switch: sells core
    C = pd.DataFrame({"A": up, "B": b, "C": np.linspace(100, 60, 300)}, idx)
    W = pd.DataFrame({"A": 1.0, "B": 0.0}, idx)
    W.iloc[150:, 0], W.iloc[150:, 1] = 0.0, 1.0                  # realizes A's profit in the middle of the year
    p = pf.simulate_core_sleeve(W, C, C, {"C": 1.0}, sleeve=0.5, policy="band", band=0.02, cost_bps=0.0,
                                exec="close", initial=1000.0)
    t = p.net.taxes.set_index("year")
    assert t.loc[2021, "realized_sleeve"] > 0 and t.loc[2021, "realized_core"] < 0
    assert t.loc[2021, "tax"] == pytest.approx(0.15 * (t.loc[2021, "realized_sleeve"] + t.loc[2021, "realized_core"]))


def test_risk_split_shares_add_up():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2020-01-01", periods=2000)
    c = pd.Series(rng.normal(0.0003, 0.01, 2000), idx)
    s = 0.5 * c + pd.Series(rng.normal(0.0005, 0.02, 2000), idx)
    x = pf.risk_split(c, s, 0.2)
    assert 0 < x["risk_share"] < 1 and x["corr"] > 0.1
    assert pf.risk_split(c, s, 0.0)["risk_share"] == pytest.approx(0.0)
    assert pf.risk_split(c, c, 0.3)["risk_share"] == pytest.approx(0.3)   # same series: risk = weight


def test_joint_bootstrap_identical_sleeve_changes_nothing_but_tax():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2010-01-01", periods=3000)
    c = pd.Series(rng.normal(0.0004, 0.01, 3000), idx)
    d = pf.joint_bootstrap(c, c, fractions=(0.0, 0.3), policy="never", n_paths=200, years=5, tax=0.0, seed=1)
    a, b = d[d.f == 0.0].cagr.to_numpy(), d[d.f == 0.3].cagr.to_numpy()
    assert np.allclose(a, b, atol=1e-12)                          # sleeve equal to the core: same portfolio
    z = pf.joint_bootstrap(c, c - c.mean() - 0.001, fractions=(0.0, 0.3), policy="annual", n_paths=200, years=5,
                           seed=1)
    assert z[z.f == 0.3].beats_core.astype(float).mean() < 0.2    # a sleeve that loses money almost never helps


# ---------------------------------------------------------------- monthly contributions
def test_contributions_unit_curve_ignores_flows_and_irr_matches_constant_growth():
    idx = pd.bdate_range("2020-01-01", periods=1260)
    g = 1.0004 ** np.arange(len(idx))                             # ~10.6% per year, no volatility
    C = pd.DataFrame({"A": 100 * g, "C": 100 * g}, idx)
    W = pd.DataFrame({"A": 1.0}, idx)
    p = pf.simulate_core_sleeve(W, C, C, {"C": 1.0}, sleeve=0.3, cost_bps=0.0, tax_rate=0.0, exec="close",
                                initial=1000.0, contrib=500.0)
    n = p.net
    assert n.flows.sum() == pytest.approx(500.0 * (len(set(zip(idx.year, idx.month))) - 1))
    assert np.allclose(n.unit.to_numpy(), g, rtol=1e-9)           # the unit earns what the asset earns
    yearly = 1.0004 ** 252 - 1
    assert p.stats("net")["irr_liq"] == pytest.approx(yearly, abs=5e-3)
    assert p.stats("net")["contributed"] == pytest.approx(1000.0 + n.flows.sum())


def test_directed_contributions_pull_sleeve_toward_target_without_selling():
    W, O, C = market()
    kw = dict(sleeve=0.2, policy="never", initial=1000.0, contrib=1000.0)
    split = pf.simulate_core_sleeve(W, O, C, CORE, contrib_mode="split", **kw)
    tgt = pf.simulate_core_sleeve(W, O, C, CORE, contrib_mode="target", **kw)
    dev = lambda r: ((r.net.sleeve / r.net.equity).iloc[60:] - 0.2).abs().mean()   # noqa: E731
    assert dev(tgt) < dev(split)
    assert tgt.net.rebalances == 0 and split.net.rebalances == 0
    assert tgt.net.flows.sum() == split.net.flows.sum()
    with pytest.raises(ValueError):
        pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.2, contrib=1.0, contrib_mode="x")


def test_no_contribution_keeps_previous_behaviour():
    W, O, C = market()
    a = pf.simulate_core_sleeve(W, O, C, CORE, sleeve=0.2, policy="annual")
    assert (a.net.flows == 0).all() and a.net.unit is a.net.equity
    assert np.isnan(a.stats("net")["irr_liq"])


def test_annual_plus_band_does_both():
    W, O, C = market()
    kw = dict(sleeve=0.25, band=0.05)
    an = pf.simulate_core_sleeve(W, O, C, CORE, policy="annual", **kw)
    bd = pf.simulate_core_sleeve(W, O, C, CORE, policy="band", **kw)
    ab = pf.simulate_core_sleeve(W, O, C, CORE, policy="annual_band", **kw)
    share = (ab.net.sleeve / ab.net.equity).iloc[1:]
    assert share.max() < 0.25 + 0.05 + 0.03 and share.min() > 0.25 - 0.05 - 0.03      # the band holds all year
    first = share.groupby(share.index.year).head(1).iloc[1:]
    assert (first - 0.25).abs().max() < 0.01                                          # and in January it goes back to the target
    assert ab.net.rebalances >= max(an.net.rebalances, bd.net.rebalances)
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2010-01-01", periods=3000)
    c = pd.Series(rng.normal(0.0004, 0.01, 3000), idx)
    s = pd.Series(rng.normal(0.0010, 0.03, 3000), idx)
    d = {p_: pf.joint_bootstrap(c, s, fractions=(0.0, 0.25), policy=p_, n_paths=300, years=5, seed=2) for p_ in
         ("never", "annual", "band", "annual_band")}
    d = {k: v[v.f == 0.25] for k, v in d.items()}
    assert d["annual_band"].sleeve_final.max() <= d["band"].sleeve_final.max() + 1e-9
    assert d["annual_band"].sleeve_final.max() < d["never"].sleeve_final.max()


def test_annual_with_tolerance_only_acts_in_january_when_outside_the_band():
    W, O, C = market()
    kw = dict(sleeve=0.25, band=0.05)
    an = pf.simulate_core_sleeve(W, O, C, CORE, policy="annual", **kw)
    tol = pf.simulate_core_sleeve(W, O, C, CORE, policy="annual_tol", **kw)
    wide = pf.simulate_core_sleeve(W, O, C, CORE, policy="annual_tol", sleeve=0.25, band=0.99)
    nv = pf.simulate_core_sleeve(W, O, C, CORE, policy="never", sleeve=0.25)
    assert tol.net.rebalances <= an.net.rebalances
    assert wide.net.rebalances == 0
    assert abs(wide.net.equity.iloc[-1] / nv.net.equity.iloc[-1] - 1) < 1e-12
    share = tol.net.sleeve / tol.net.equity
    first = share.groupby(share.index.year).head(1).iloc[1:]
    assert ((first - 0.25).abs() <= 0.05 + 0.01).all()          # after January the sleeve is within the band
