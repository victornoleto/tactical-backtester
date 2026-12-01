"""tbt/robust.py: permutation test, PSR/DSR and bootstrap. What does each REPORT number actually guarantee?

    python -m audit.robust.check_robust_stats
"""
import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from statistics import NormalDist

from audit.infra._common import COMPOSER, OUT, h, np, panels, pd, report

from tbt import robust as rb
from tbt.composer import Symphony
from tbt.sim import simulate
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")
N_ = NormalDist()
N_PERM = 150


def perm_sym(sid):
    """Permutation p-value (same function as the project) for any symphony of the screening."""
    try:
        sym = Symphony(json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8")))
        C, O = panels(sym.tickers())
        W = sym.weights(C)
        st = max(C.index[260], pd.Timestamp("2012-01-03"))
        r = rb.permutation_test(W, O, C, start=st, n_perm=N_PERM, seed=1)
        return {"id": sid, "p": r["p_value_sharpe"], "sharpe": r["sharpe_real"], "perm_med": r["sharpe_perm_median"]}
    except Exception as e:  # noqa: BLE001
        return {"id": sid, "p": np.nan, "error": str(e)[:60]}


def noise_market(seed):
    """Market WITHOUT predictability: real QQQ returns shuffled day by day (i.i.d.)."""
    rng = np.random.default_rng(seed)
    C, O = panels(["QQQ"])
    gap = (O["QQQ"] / C["QQQ"].shift()).dropna().to_numpy()
    intra = (C["QQQ"] / O["QQQ"]).iloc[1:].to_numpy()
    ix = rng.permutation(len(gap))[:3780]
    o = np.empty(len(ix)); c = np.empty(len(ix)); prev = 100.0
    for t, i in enumerate(ix):
        o[t] = prev * gap[i]; c[t] = o[t] * intra[i]; prev = c[t]
    idx = pd.bdate_range("2012-01-03", periods=len(ix))
    return pd.DataFrame({"QQQ": o}, idx), pd.DataFrame({"QQQ": c}, idx)


def noise_trial(seed):
    """Picks the 3 best of 300 random rules in a market without predictability and runs the permutation."""
    rng = np.random.default_rng(1000 + seed)
    O, C = noise_market(seed)
    p = C["QQQ"]
    from tbt import indicators as ind
    rules = []
    for _ in range(300):
        kind = rng.integers(3)
        if kind == 0:
            n = int(rng.integers(5, 250)); w = (p > ind.sma(p, n)).astype(float)
        elif kind == 1:
            a, b = sorted(rng.integers(3, 250, 2)); w = (ind.sma(p, int(a)) > ind.sma(p, int(b) + 1)).astype(float)
        else:
            n, x = int(rng.integers(2, 30)), float(rng.uniform(20, 80)); w = (ind.rsi(p, n) < x).astype(float)
        W = pd.DataFrame({"QQQ": w})
        if not (w.loc[C.index[260]:] != 0).any():   # rule that never invests: tbt.sim.simulate breaks (k = 0)
            continue
        s = simulate(W, O, C, start=C.index[260], exec="next_open", tax_rate=0, with_net=False).stats("gross")
        rules.append((s["sharpe"], W))
    rules.sort(key=lambda t: -t[0])
    out = []
    for shp, W in rules[:3]:
        r = rb.permutation_test(W, O, C, start=C.index[260], n_perm=N_PERM, seed=seed)
        out.append({"seed": seed, "sharpe_chosen": shp, "p": r["p_value_sharpe"]})
    med = float(np.median([t[0] for t in rules]))
    for o_ in out:
        o_["sharpe_median_of_300"] = med
    return out


def paired_boot(rs, rq, n=3000, block=20, seed=0):
    rng = np.random.default_rng(seed)
    A = np.column_stack([rs, rq])
    d = np.empty(n)
    for k in range(n):
        ix = rb.stationary_idx(len(A), len(A), block, rng)
        x = A[ix]
        d[k] = x[:, 0].mean() / x[:, 0].std() - x[:, 1].mean() / x[:, 1].std()
    return d * np.sqrt(252)


def jk_memmel(a, b):
    """Jobson-Korkie test with the Memmel correction for a Sharpe difference (paired returns)."""
    T = len(a)
    s1, s2 = a.mean() / a.std(ddof=1), b.mean() / b.std(ddof=1)
    rho = np.corrcoef(a, b)[0, 1]
    v = (2 * (1 - rho) + 0.5 * (s1**2 + s2**2 - 2 * s1 * s2 * rho**2)) / T
    z = (s1 - s2) / np.sqrt(v)
    return z, 1 - N_.cdf(z)


if __name__ == "__main__":
    with report("check_robust_stats"):
        # ------------------------------------------------------------------ permutation
        h("1. Permutation: minimum possible p-value and the +1 correction")
        print(f"tbt/robust.py:162 uses p = mean(perm >= real). With 300 permutations the smallest non-zero p is 1/300 = {1/300:.4f};")
        print(f"the correct estimator is (k+1)/(n+1), minimum {1/301:.4f}. 'p < 0.01' is the best the test can say.")
        print(f"Bonferroni for the choice among 395 candidates would require p <  {0.05/395:.5f}: unattainable with 300 permutations.")

        h("2. Permutation: does the test tell the chosen from the NOT chosen?")
        scr = pd.read_csv("output/composer/composer_screen_all.csv")
        scr = scr[scr["error"].isna() & (scr["n_if"] > 0)]
        scr = scr[pd.to_datetime(scr["start"]) <= pd.Timestamp("2012-01-13")]
        short = {v["ids"][0] for k, v in SPECS.items() if k != "blend"}
        pool = scr[~scr["id"].isin(short)].sample(48, random_state=7)
        cache = OUT / "perm_not_chosen.csv"
        if cache.exists():      # the permutations take ~15 min; reuses the saved result
            pr = pd.read_csv(cache)
        else:
            with ProcessPoolExecutor(12) as ex:
                pr = pd.DataFrame(list(ex.map(perm_sym, pool["id"])))
            pr = pr.merge(scr[["id", "name", "net_sharpe", "oos_net_sharpe"]], on="id").dropna(subset=["p"])
            pr.to_csv(cache, index=False)
        print(f"{len(pr)} symphonies drawn from the screening (full window, outside the shortlist), {N_PERM} permutations each:")
        print(f"  p < 0.01: {(pr.p < 0.01).mean():.0%} · p < 0.05: {(pr.p < 0.05).mean():.0%} · median p {pr.p.median():.3f}")
        lo, hi = pr[pr.oos_net_sharpe < pr.oos_net_sharpe.median()], pr[pr.oos_net_sharpe >= pr.oos_net_sharpe.median()]
        print(f"  p < 0.05 in the WORSE-Sharpe-OOS half: {(lo.p < 0.05).mean():.0%} · in the better-OOS half: {(hi.p < 0.05).mean():.0%}")
        print(f"  rank corr (p, OOS Sharpe): {pr.p.rank().corr(pr.oos_net_sharpe.rank()):+.2f}")
        print("=> if almost all the screening's timing rules pass, 'p < 0.01' does not distinguish the shortlist from the rest.")

        h("3. Permutation in a market WITHOUT predictability, after picking the best of 300 rules")
        with ProcessPoolExecutor(8) as ex:
            nz = pd.DataFrame([r for rs_ in ex.map(noise_trial, range(8)) for r in rs_])
        print(nz.round(3).to_string(index=False))
        print(f"p < 0.05 on {(nz.p < 0.05).mean():.0%} of the rules chosen by Sharpe on pure noise (expected without selection: 5%).")
        print("=> the test measures 'the timing coincided with the returns in THIS sample', not 'the rule has predictive power'.")
        print("   After selecting by performance, a small p is almost automatic.")

        # ------------------------------------------------------------------ PSR / DSR
        h("4. DSR: sensitivity to N and to the variance of the trial Sharpes")
        tr395 = pd.read_csv("output/composer/composer_screen_all.csv")["net_sharpe"].dropna().to_numpy()
        fullc = pd.read_csv("output/composer/composer_screen_full.csv")
        tr_full = fullc.loc[fullc["error"].isna(), "net_sharpe"].dropna().to_numpy()
        print(f"Screening Sharpes (n={len(tr395)}): std {tr395.std(ddof=1):.3f} · universe (n={len(tr_full)}): std {tr_full.std(ddof=1):.3f}")
        rows, rets = [], {}
        for key, sp in SPECS.items():
            spec = Spec(sp["ids"])
            C, O = panels(spec.tickers() | {"QQQ", "SPY"})
            st = C.index[260]
            s = simulate(spec(C), O, C, start=st, exec="next_open")
            b = simulate(pd.DataFrame({"QQQ": 1.0}, index=C.index), O, C, start=st, exec="close", cost_bps=0)
            rn, rq = s.net.equity.pct_change().dropna(), b.gross.equity.pct_change().dropna()
            rets[key] = (rn, rq, s.gross.equity.pct_change().dropna())
            d0 = rb.deflated_sharpe(rn, len(tr395), tr395)
            d1 = rb.deflated_sharpe(rn, len(tr_full), tr_full)
            d2 = rb.deflated_sharpe(rn.loc["2012-01-03":], len(tr395), tr395)
            d3 = rb.deflated_sharpe(rn, 27405 if key == "blend" else len(tr395), tr395)
            rows.append({"strategy": sp["name"][:24], "Sharpe after tax": d0["sharpe_annual"],
                         "SR0 (N=395)": d0["sharpe_expected_by_chance"], "DSR REPORT (N=395)": d0["DSR"],
                         "SR0 (N=1902, universe var)": d1["sharpe_expected_by_chance"], "DSR N=1902": d1["DSR"],
                         "DSR 2012+ only (same window as the trials)": d2["DSR"],
                         "DSR N=27,405 (blends)": d3["DSR"] if key == "blend" else np.nan})
        print(pd.DataFrame(rows).set_index("strategy").round(3).to_string())
        print("Notes: (i) the DSR assumes independent trials with a true Sharpe of zero; the 395 are correlated")
        print("(same assets) and have market beta, so the spread of the Sharpes mixes skill, beta and window;")
        print("(ii) the Sharpe used has rf = 0; (iii) the strategy's T (2003/2008+) differs from the trials' window (2012+).")

        h("5. 'PSR > QQQ' treats QQQ's Sharpe as a known constant. Paired test of the Sharpe difference:")
        rows = []
        for key, sp in SPECS.items():
            rn, rq, rg = rets[key]
            j = pd.concat([rn, rq, rg], axis=1, keys=["s", "q", "g"]).dropna()
            d = paired_boot(j.s.to_numpy(), j.q.to_numpy())
            dg = paired_boot(j.g.to_numpy(), j.q.to_numpy(), seed=1)
            z, p = jk_memmel(j.s.to_numpy(), j.q.to_numpy())
            psr = rb.psr(rn, j.q.mean() / j.q.std() * np.sqrt(252))
            sh_s = j.s.mean() / j.s.std() * np.sqrt(252)
            # CI of the Sharpe itself (stationary bootstrap)
            rng = np.random.default_rng(5)
            bs = []
            x = j.s.to_numpy()
            for _ in range(2000):
                ix = rb.stationary_idx(len(x), len(x), 20, rng)
                bs.append(x[ix].mean() / x[ix].std() * np.sqrt(252))
            rows.append({"strategy": sp["name"][:24], "years": len(j) / 252, "Sharpe after tax": sh_s,
                         "95% CI Sharpe": f"[{np.quantile(bs, .025):.2f}, {np.quantile(bs, .975):.2f}]",
                         "Sharpe QQQ": j.q.mean() / j.q.std() * np.sqrt(252), "PSR>QQQ (REPORT)": psr,
                         "P(diff>0) paired bootstrap after tax": (d > 0).mean(), "same, gross": (dg > 0).mean(),
                         "95% CI diff": f"[{np.quantile(d, .025):+.2f}, {np.quantile(d, .975):+.2f}]", "JK-Memmel p": p})
        print(pd.DataFrame(rows).set_index("strategy").round(3).to_string())

        # ------------------------------------------------------------------ bootstrap
        h("6. Bootstrap on the AFTER-TAX curve: the tax-payment steps")
        rn, rq, rg = rets["blend"]
        first = rn.groupby(rn.index.year).head(1)
        gfirst = rg.reindex(first.index)
        tx = (first - gfirst)
        print("Blend 4: return on the 1st trading day of the year, after-tax curve − pre-tax curve (it is the tax going out in a single day):")
        print((tx * 100).round(2).to_string())
        print(f"these {len(tx)} days account for {((first - rn.mean())**2).sum() / ((rn - rn.mean())**2).sum():.1%} of the variance "
              f"of the after-tax series; after-tax vol {rn.std() * np.sqrt(252):.2%} × pre-tax {rg.std() * np.sqrt(252):.2%}")
        print("In the bootstrap these days are drawn as ordinary returns, out of order with the gain that generated them:")
        print("the mean is preserved, but a path may have 0 or 20 'tax days' in 10 years.")
        print("\nThe REPORT's P(beat QQQ over 10 years) compares the strategy AFTER TAX × QQQ PRE-TAX. With QQQ taxed at liquidation:")
        rows = []
        for key, sp in SPECS.items():
            bt = pd.read_csv(f"output/robust/{key}_boot10.csv", header=[0, 1])
            s_c, q_c = bt[("strategy after tax", "cagr")], bt[("QQQ", "cagr")]
            tot = (1 + q_c) ** 10
            q_liq = (tot - 0.15 * np.maximum(tot - 1, 0)) ** 0.1 - 1
            rows.append({"strategy": sp["name"][:24], "REPORT: P(> QQQ pre-tax)": (s_c > q_c).mean(),
                         "P(> QQQ liquidated after tax)": (s_c > q_liq).mean(), "median strategy CAGR": s_c.median(),
                         "median QQQ": q_c.median(), "median QQQ liq.": q_liq.median()})
        print(pd.DataFrame(rows).set_index("strategy").map("{:.1%}".format).to_string())
