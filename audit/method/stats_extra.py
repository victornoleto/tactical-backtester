"""Missing tests: White Reality Check / Hansen SPA on the universe and an interest-rate regime analysis.

    python -m audit.method.stats_extra

Reality Check (White, 2000) and SPA (Hansen, 2005): "does the BEST of N strategies beat the benchmark, or is it just the
maximum of N draws?". Daily performance measure relative to QQQ, risk-adjusted:
    d_k,t = r_k,t / sigma_k − r_QQQ,t / sigma_QQQ      (mean > 0  <=>  Sharpe above QQQ's)
Stationary bootstrap (blocks of ~20 days) resampling the DATES, the same for all strategies.
"""
import warnings

from audit.infra._common import OUT, h, np, panels, pd, report, universe_returns

from tbt import robust as rb
from tbt.sim import simulate
from audit.method.rf_costs import rf_series
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")


def rc_spa(D: np.ndarray, n_boot=2000, block=20, seed=0):
    """D: T × N (daily performance relative to the benchmark). Returns the RC and SPA p-values (consistent)."""
    T, N = D.shape
    rng = np.random.default_rng(seed)
    mu = D.mean(axis=0)
    # long-run variance by bootstrap (to studentize the SPA)
    boot_means = np.empty((n_boot, N))
    for b in range(n_boot):
        ix = rb.stationary_idx(T, T, block, rng)
        boot_means[b] = D[ix].mean(axis=0)
    omega = boot_means.std(axis=0, ddof=1) * np.sqrt(T)
    omega = np.where(omega > 0, omega, np.inf)
    rc_stat = np.sqrt(T) * mu.max()
    rc_dist = (np.sqrt(T) * (boot_means - mu)).max(axis=1)
    spa_stat = max(0.0, (np.sqrt(T) * mu / omega).max())
    thr = -np.sqrt(2 * np.log(np.log(T))) * omega / np.sqrt(T)
    g = np.where(mu >= thr, mu, 0.0)                    # Hansen's "consistent" recentering
    spa_dist = np.maximum(0.0, (np.sqrt(T) * (boot_means - g) / omega).max(axis=1))
    return {"N": N, "T": T, "best (annualized mean of d)": mu.max() * 252, "RC p": float((rc_dist >= rc_stat).mean()),
            "SPA p": float((spa_dist >= spa_stat).mean()), "k_best": int(mu.argmax())}


if __name__ == "__main__":
    with report("stats_extra"):
        R = universe_returns()
        meta = pd.read_csv(OUT / "oos_fix.csv").set_index("id")
        q = pd.read_csv("data/ohlc/QQQ.csv", index_col="date", parse_dates=True)["close"].pct_change().reindex(R.index)

        h("1. Reality Check / SPA: does the best symphony beat QQQ (on Sharpe) after discounting the N trials?")
        rows = []
        tests = [("IN-SAMPLE of the authors: full window 2012 → today", None, "2012-01-13"),
                 ("OUT OF SAMPLE: edited up to 2022-12-31, evaluated from 2023-01 → today", "2022-12-31", None),
                 ("OUT OF SAMPLE: edited up to 2023-12-31, evaluated from 2024-01 → today", "2023-12-31", None),
                 ("OUT OF SAMPLE: edited up to 2024-12-31, evaluated from 2025-01 → today", "2024-12-31", None)]
        for lab, T0, need_start in tests:
            if T0 is None:
                ids = [i for i in meta.index if pd.Timestamp(meta.loc[i, "start"]) <= pd.Timestamp(need_start)]
                X = R[ids].dropna(how="all")
            else:
                ids = [i for i in meta.index if pd.Timestamp(meta.loc[i, "oos_start"]) <= pd.Timestamp(T0)
                       and pd.Timestamp(meta.loc[i, "start"]) <= pd.Timestamp(T0)]
                X = R.loc[pd.Timestamp(T0) + pd.Timedelta(days=1):, ids]
            X = X.dropna(axis=1, how="any")
            X = X.loc[:, X.std() * np.sqrt(252) >= 0.08]
            X = X.T.drop_duplicates().T                           # identical remixes
            qq = q.reindex(X.index).fillna(0.0)
            D = (X / X.std()).sub(qq / qq.std(), axis=0).to_numpy()
            r = rc_spa(D)
            sh = X.mean() / X.std() * np.sqrt(252)
            qs = qq.mean() / qq.std() * np.sqrt(252)
            best = X.columns[r.pop("k_best")]
            rows.append({"test": lab, **r, "Sharpe QQQ": qs, "median Sharpe": sh.median(), "best Sharpe": sh.max(),
                         "% with Sharpe > QQQ": (sh > qs).mean(), "best": str(meta.loc[best].get("id", best))[:8] if False else best[:10]})
        out = pd.DataFrame(rows).set_index("test")
        print(out.drop(columns=["best (annualized mean of d)"]).round(3).T.to_string())
        print("\nReading: small p = the best beats QQQ beyond what chance would explain with N trials.")
        print("The in-sample test rejects (expected: the authors optimized on that window and it does not discount that).")
        print("The out-of-sample tests say whether ANY symphony held up after being published.")
        out.to_csv(OUT / "reality_check.csv")

        h("2. Interest-rate regime: performance with rates rising × falling and with rates high × low")
        keys = ["blend", "simple_sp500", "beat_v2", "qld_ftlt", "pop_bot"]
        eq = {}
        for key in keys:
            spec = Spec(SPECS[key]["ids"])
            C, O = panels(spec.tickers() | {"QQQ", "IEF"})
            s = simulate(spec(C), O, C, start="2008-06-10", exec="next_open")
            eq[SPECS[key]["name"][:16]] = s.gross.equity.pct_change()
        C, O = panels(["QQQ", "IEF", "BIL"])
        eq["B&H QQQ"] = C["QQQ"].pct_change().loc["2008-06-10":]
        E = pd.DataFrame(eq).dropna()
        rf = rf_series(E.index)
        y1 = (1 + rf).rolling(252).apply(np.prod, raw=True) - 1          # 1-year rate (T-bill return over 12 months)
        ief12 = C["IEF"].pct_change(252).reindex(E.index)
        reg = pd.DataFrame({
            "high short rate (T-bill 12m > 3%)": y1 > 0.03,
            "low short rate (< 1%)": y1 < 0.01,
            "long rates rising (IEF 12m < T-bill 12m)": ief12 < y1,
            "long rates falling (IEF 12m > T-bill 12m)": ief12 >= y1,
        }).shift(1).fillna(False)                                      # regime known the day before
        rows = []
        for lab in reg:
            m = reg[lab]
            x = E[m]
            ex = x.sub(rf[m], axis=0)
            row = {"regime": lab, "% of days": m.mean()}
            for c in E:
                row[c] = f"{(1 + x[c]).prod() ** (252 / len(x)) - 1:.0%} / {ex[c].mean() / ex[c].std() * np.sqrt(252):.2f}"
            rows.append(row)
        rg = pd.DataFrame(rows).set_index("regime")
        rg["% of days"] = rg["% of days"].map("{:.0%}".format)
        print("annualized return / Sharpe in excess of the T-bill, gross, close→open, 2008-06 → 2026-11:")
        print(rg.T.to_string())
        print("\nTime in each protection asset by regime (Blend 4):")
        spec = Spec(SPECS["blend"]["ids"])
        Cb, Ob = panels(spec.tickers())
        Wb = spec(Cb).reindex(E.index)
        prot = Wb[[c for c in Wb.columns if c in ("BIL", "SHY", "SHV", "BND", "IEF", "TLT", "PSQ")]]
        print(pd.DataFrame({lab: prot[reg[lab]].mean() for lab in reg}).round(3).to_string())
