"""Real walk-forward of simple rules and a strategy built from first principles.

    python -m audit.gaps.gap_strategy

Part A: family of 128 rules (SPY trend + buy-the-dip by RSI, QQQ or QLD, protection in SHY).
         The parameters are re-chosen every N years using past data only (a true walk-forward).
Part B: "first-principles" strategy with canonical parameters fixed BEFORE looking at the result
         (SMA200 trend with a band + volatility target + maximum 2x leverage via QLD).
All in the project's simulator: signal at the close, order at the next open, 5 bps, 15% annual tax.
"""
import itertools
import warnings
from concurrent.futures import ProcessPoolExecutor

from audit.infra._common import OUT, h, np, panels, pd, report

from tbt import indicators as ind
from tbt import robust as rb
from tbt.sim import simulate
from audit.method.rf_costs import rf_series
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")
T0 = pd.Timestamp("2007-07-05")
GRID = list(itertools.product((100, 150, 200, 250), (1, 10, 21, 50), (0.0, 0.02), (None, 30), ("QQQ", "QLD")))


def data():
    Cf, _ = panels(["SPY", "QQQ"], trim=False)         # signals with the full history (without losing warm-up)
    C, O = panels(["QQQ", "QLD", "SHY"])
    return Cf, C, O


def rule_weights(Cf, index, slow, fast, band, dip, asset):
    spy, qqq = Cf["SPY"].dropna(), Cf["QQQ"]
    f = spy if fast == 1 else ind.sma(spy, fast)
    s = ind.sma(spy, slow)
    trend = ind.hysteresis(f > s * (1 + band), f < s * (1 - band)) if band else (f > s).astype(float)
    on = trend.reindex(index).fillna(0.0) > 0
    if dip:
        on = on | (ind.rsi(qqq, 10).reindex(index) < dip)
    w = pd.DataFrame(0.0, index=index, columns=["QQQ", "QLD", "SHY"])
    w[asset] = on.astype(float)
    w["SHY"] = 1.0 - w[asset]
    return w


def principled(Cf, index, sma_n=200, band=0.02, vol_n=20, target=0.20, max_lev=2.0, step=0.25):
    """Trend (QQQ × SMA with a band) + volatility target; exposure 0..2x with QQQ/QLD, rest in SHY."""
    q = Cf["QQQ"].dropna()
    m = ind.sma(q, sma_n)
    regime = ind.hysteresis(q > m * (1 + band), q < m * (1 - band))
    lev = (target / ind.realized_vol(q, vol_n)).clip(0, max_lev)
    lev = ((lev / step).round() * step * regime).reindex(index).fillna(0.0)
    w = pd.DataFrame(0.0, index=index, columns=["QQQ", "QLD", "SHY"])
    w["QLD"] = (lev - 1).clip(lower=0)
    w["QQQ"] = np.where(lev > 1, 2 - lev, lev)
    w["SHY"] = 1 - w["QQQ"] - w["QLD"]
    return w


def sim_rule(g):
    Cf, C, O = data()
    w = rule_weights(Cf, C.index, *g)
    s = simulate(w, O, C, start=T0, exec="next_open", with_net=False)
    return s.gross.equity.pct_change().fillna(0.0).to_numpy()


def shp(r):
    return r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else np.nan


def stats_row(name, s, rf):
    g, n = s.stats("gross"), s.stats("net")
    rn = s.net.equity.pct_change().iloc[1:]
    return {"strategy": name, "CAGR": g["cagr"], "CAGR after tax liq.": n["cagr_liq"], "Sharpe after tax": n["sharpe"],
            "Sharpe after tax − rf": shp(rn - rf.reindex(rn.index)), "Max DD": g["max_dd"], "worst year after tax": n["worst_year"],
            "turns/year": g["rotations_yr"]}


def show(df):
    out = df.copy().astype(object)
    for c in df.columns:
        if df[c].dtype.kind == "f":
            out[c] = df[c].map((lambda v: f"{v:.2f}") if "Sharpe" in c else (lambda v: f"{v:.1f}") if "turns" in c else (lambda v: f"{v:.1%}"))
    return out.to_string()


def synth_fn(c):
    """weight_fn for rb.synthetic_test: only receives synthetic closes."""
    return principled(c, c.index)


if __name__ == "__main__":
    with report("gap_strategy"):
        Cf, C, O = data()
        rf = rf_series(C.index)
        idx = C.loc[T0:].index

        h(f"A. Walk-forward of {len(GRID)} simple rules (2007-07 → 2026-11; test from 2012)")
        with ProcessPoolExecutor(12) as ex:
            Rm = np.column_stack(list(ex.map(sim_rule, GRID, chunksize=4)))
        Rm = pd.DataFrame(Rm, index=idx)
        tr, te = Rm.loc[:"2011-12-31"], Rm.loc["2012-01-03":]
        s_tr, s_te = tr.apply(shp), te.apply(shp)
        print(f"Gross Sharpe of the 128 rules: train (2007-07→2011) median {s_tr.median():.2f} [{s_tr.min():.2f}, {s_tr.max():.2f}] · "
              f"test (2012→2026) median {s_te.median():.2f} [{s_te.min():.2f}, {s_te.max():.2f}]")
        print(f"rank correlation train × test: {s_tr.rank().corr(s_te.rank()):+.2f}")
        best_tr = int(s_tr.idxmax())
        print(f"best in train: {GRID[best_tr]} → test Sharpe {s_te[best_tr]:.2f} (percentile {(s_te < s_te[best_tr]).mean():.0%} of the 128)")
        rows = []
        W_all = {i: rule_weights(Cf, C.index, *g) for i, g in enumerate(GRID)}
        for step_y in (1, 2, 3):
            for crit in ("sharpe", "calmar"):
                W = pd.DataFrame(0.0, index=C.index, columns=["QQQ", "QLD", "SHY"])
                picks = []
                for y in range(2012, 2027, step_y):
                    a, b = pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y + step_y}-01-01")
                    past = Rm.loc[:a - pd.Timedelta(days=1)]
                    if crit == "sharpe":
                        sc = past.apply(shp)
                    else:
                        eq = (1 + past).cumprod()
                        sc = (eq.iloc[-1] ** (252 / len(eq)) - 1) / (eq / eq.cummax() - 1).min().abs()
                    k = int(sc.idxmax())
                    picks.append(k)
                    m = (C.index >= a) & (C.index < b)
                    W.loc[m] = W_all[k].loc[m]
                s = simulate(W, O, C, start="2012-01-03", exec="next_open")
                r = stats_row(f"walk-forward every {step_y} year(s), criterion {crit}", s, rf)
                r["distinct rules chosen"] = str(len(set(picks)))
                rows.append(r)
        # references on the same window
        ens = sum(W_all.values()) / len(W_all)
        rows.append(stats_row("mean of the 128 rules (choosing nothing)", simulate(ens, O, C, start="2012-01-03", exec="next_open"), rf))
        order = s_te.sort_values()
        for lab, k in (("worst rule in the test (hindsight)", int(order.index[0])), ("median rule in the test", int(order.index[len(order) // 2])),
                       ("best rule in the test (hindsight)", int(order.index[-1])), ("best training rule, fixed", best_tr)):
            rows.append(stats_row(f"{lab} {GRID[k]}", simulate(W_all[k], O, C, start="2012-01-03", exec="next_open"), rf))
        for key in ("simple_sp500", "blend"):
            spec = Spec(SPECS[key]["ids"])
            Cb, Ob = panels(spec.tickers())
            rows.append(stats_row(SPECS[key]["name"][:26], simulate(spec(Cb), Ob, Cb, start="2012-01-03", exec="next_open"), rf))
        rows.append(stats_row("B&H QQQ", simulate(pd.DataFrame({"QQQ": 1.0}, index=C.index), O, C, start="2012-01-03", exec="close", cost_bps=0), rf))
        rows.append(stats_row("B&H QLD", simulate(pd.DataFrame({"QLD": 1.0}, index=C.index), O, C, start="2012-01-03", exec="close", cost_bps=0), rf))
        wf = pd.DataFrame(rows).set_index("strategy")
        print("\nTest window 2012-01-03 → 2026-11-27:")
        print(show(wf))
        wf.to_csv(OUT / "walkforward.csv")
        qld_share = pd.Series([g[4] for g in GRID])
        print(f"\nMedian Sharpe in the test by risk asset: QQQ {s_te[qld_share == 'QQQ'].median():.2f} · QLD {s_te[qld_share == 'QLD'].median():.2f}; "
              f"with buy-the-dip {s_te[[g[3] is not None for g in GRID]].median():.2f} · without {s_te[[g[3] is None for g in GRID]].median():.2f}")

        h("B. First-principles strategy: trend (SMA200 ± 2%) + 20% vol target + max 2x (QQQ/QLD/SHY)")
        Wp = principled(Cf, C.index)
        print("exposure to the Nasdaq-100 (1 = 100% QQQ, 2 = 100% QLD): "
              + " · ".join(f"{k:.2f}x: {v:.0%}" for k, v in (Wp["QQQ"] + 2 * Wp["QLD"]).loc[T0:].round(2).value_counts(normalize=True).sort_index().items()))
        rows = []
        spec = Spec(SPECS["blend"]["ids"])
        Cb, Ob = panels(spec.tickers())
        Wb = spec(Cb)
        ssp = Spec(SPECS["simple_sp500"]["ids"])
        Cs, Os = panels(ssp.tickers())
        Ws = ssp(Cs)
        Wq = pd.DataFrame({"QQQ": 1.0}, index=C.index)
        for lab, a, b in (("2008-06-10 → 2026-11 (all)", "2008-06-10", None), ("2008-06 → 2011 (includes the crisis)", "2008-06-10", "2011-12-31"),
                          ("2012 → 2019", "2012-01-03", "2019-12-31"), ("2020 → 2026-11", "2020-01-02", None)):
            for nm, w, o, c, kw in (("Principles", Wp, O, C, dict(exec="next_open")), ("Blend 4", Wb, Ob, Cb, dict(exec="next_open")),
                                    ("Simple S&P 500", Ws, Os, Cs, dict(exec="next_open")), ("B&H QQQ", Wq, O, C, dict(exec="close", cost_bps=0))):
                r = stats_row(nm, simulate(w, o, c, start=a, end=b, **kw), rf)
                rows.append({"period": lab, **r})
        pr = pd.DataFrame(rows).set_index(["period", "strategy"])
        print(show(pr))
        pr.to_csv(OUT / "principled.csv")

        h("B2. Parameter plateau: 243 variants of the first-principles strategy (nothing was chosen by performance)")
        var = []
        for sma_n, band, vol_n, target, step in itertools.product((150, 200, 250), (0.0, 0.02, 0.04), (10, 20, 40), (0.15, 0.20, 0.25), (0.25, 0.5, 1.0)):
            s = simulate(principled(Cf, C.index, sma_n, band, vol_n, target, 2.0, step), O, C, start="2008-06-10", exec="next_open")
            g, n = s.stats("gross"), s.stats("net")
            var.append({"sma": sma_n, "band": band, "vol_n": vol_n, "target": target, "step": step, "cagr_liq": n["cagr_liq"],
                        "sharpe_after_tax": n["sharpe"], "maxdd": g["max_dd"], "rot": g["rotations_yr"]})
        var = pd.DataFrame(var)
        var.to_csv(OUT / "principled_variants.csv", index=False)
        base = var[(var.sma == 200) & (var.band == 0.02) & (var.vol_n == 20) & (var.target == 0.20) & (var.step == 0.25)].iloc[0]
        print(var[["cagr_liq", "sharpe_after_tax", "maxdd", "rot"]].describe(percentiles=[.05, .25, .5, .75, .95]).round(3).loc[["min", "5%", "25%", "50%", "75%", "95%", "max"]].to_string())
        print(f"canonical: CAGR liq. {base.cagr_liq:.1%} · Sharpe after tax {base.sharpe_after_tax:.2f} · max DD {base.maxdd:.1%} · "
              f"Sharpe percentile among the variants: {(var.sharpe_after_tax < base.sharpe_after_tax).mean():.0%} (near 50% = no fine-tuning)")
        print("Median Sharpe after tax by parameter:")
        for p in ("sma", "band", "vol_n", "target", "step"):
            print(f"  {p}: " + " · ".join(f"{k} → {v:.2f}" for k, v in var.groupby(p).sharpe_after_tax.median().items()))
        qs = simulate(Wq, O, C, start="2008-06-10", exec="close", cost_bps=0)
        print(f"B&H QQQ on the same window: CAGR liq. {qs.stats('net')['cagr_liq']:.1%} · Sharpe {qs.stats('gross')['sharpe']:.2f} · max DD {qs.stats('gross')['max_dd']:.1%}")
        print(f"variants with Sharpe after tax > QQQ: {(var.sharpe_after_tax > qs.stats('gross')['sharpe']).mean():.0%} · with CAGR liq. > QQQ liq.: "
              f"{(var.cagr_liq > qs.stats('net')['cagr_liq']).mean():.0%} · with smaller DD: {(var.maxdd > qs.stats('gross')['max_dd']).mean():.0%}")

        h("B3. Long history with simulated testfol.io series (1986 → 2026, includes 2000-2002), close-only engine")
        from tbt.data import load_prices
        from tbt.engine import backtest
        P = load_prices()
        Wl = principled(P, P.index)[["QQQ", "QLD"]]            # SHY does not exist in the long series: the remainder becomes cash
        for cr in (0.0, 0.03):
            bt = backtest(P, Wl, delay=2, cash_rate=cr, cost_bps=5, name="principles").stats()
            print(f"Principles (execution at the next day's close, cash at {cr:.0%}): CAGR {bt['cagr']:.1%} · Sharpe {bt['sharpe']:.2f} · "
                  f"max DD {bt['max_dd']:.1%} · worst year {bt['worst_year']:.1%}")
        for t in ("QQQ", "QLD"):
            b = backtest(P, pd.DataFrame({t: 1.0}, index=P.index), cost_bps=0).stats()
            print(f"B&H {t}: CAGR {b['cagr']:.1%} · Sharpe {b['sharpe']:.2f} · max DD {b['max_dd']:.1%}")
        for a, b_ in (("1986-01-01", "1999-12-31"), ("2000-01-01", "2002-12-31"), ("2003-01-01", "2007-12-31"), ("2008-01-01", "2009-12-31"), ("2010-01-01", "2026-12-31")):
            x = backtest(P, Wl, delay=2, cash_rate=0.03, cost_bps=5, start=a, end=b_).stats()
            y = backtest(P, pd.DataFrame({"QQQ": 1.0}, index=P.index), cost_bps=0, start=a, end=b_).stats()
            print(f"  {a[:4]}–{b_[:4]}: principles {x['cagr']:.1%} (DD {x['max_dd']:.0%}) × QQQ {y['cagr']:.1%} (DD {y['max_dd']:.0%})")

        h("B4. Synthetic markets (120-day blocks, 100 paths of 10 years), with the year basis corrected")
        df = rb.synthetic_test(synth_fn, O, C, years=10, n_paths=100, mean_block=120, seed=11)
        L, warm = 10 * 252 + 300, 300
        ix = pd.bdate_range("2000-01-03", periods=L)
        y_cal = (ix[-1] - ix[warm]).days / 365.25
        s_tot, b_tot = (1 + df.cagr) ** y_cal, (1 + df.bench_cagr) ** 10
        s_net = (1 + df.cagr_after_tax) ** y_cal
        b_net = b_tot - 0.15 * np.maximum(b_tot - 1, 0)
        yt = (L - warm - 1) / 252
        print(f"median CAGR {np.median(s_tot ** (1 / yt) - 1):.1%} · after tax liq. {np.median(s_net ** (1 / yt) - 1):.1%} · "
              f"B&H QQQ {np.median(b_tot ** (1 / yt) - 1):.1%} · B&H QQQ liq. {np.median(b_net ** (1 / yt) - 1):.1%}")
        print(f"P(CAGR > B&H) {(s_tot > b_tot).mean():.0%} · P(after tax liq. > B&H liq.) {(s_net > b_net).mean():.0%} · "
              f"median max DD {df.max_dd.median():.0%} × B&H {df.bench_dd.median():.0%} · P(smaller DD) {(df.max_dd > df.bench_dd).mean():.0%}")
        print("(Blend 4 on the same test, corrected: P(CAGR > B&H) 63% · P(after tax) 54% · P(smaller DD) 93%; see check_robust_synth)")
