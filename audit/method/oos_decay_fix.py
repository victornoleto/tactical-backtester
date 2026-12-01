"""Re-simulates the universe to redo the oos_decay without the three problems of the original:
  (a) the original's "historical" Sharpe includes the OOS period  -> here: pre-edit only × post-edit only
  (b) strategy with annual tax × QQQ pre-tax                  -> here: gross × gross and liquidated × liquidated
  (c) nothing is stored for joint tests                    -> here: gross daily returns of all of them

    python -m audit.method.oos_decay_fix run        # ~1,650 symphonies, processes in parallel (long)
    python -m audit.method.oos_decay_fix report     # tables (fast)

Outputs: audit/out/oos_fix.csv, audit/out/universe_returns.npz
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor

from audit.infra._common import COMPOSER, OUT, catalog, h, np, panels, pd, report

warnings.filterwarnings("ignore")
COMMON_START = pd.Timestamp("2012-01-03")
TAX = 0.15


def _sh(r):
    r = r[np.isfinite(r)]
    sd = r.std(ddof=1) if len(r) > 2 else 0
    return float(r.mean() / sd * np.sqrt(252)) if sd > 0 else np.nan


def one(args):
    sid, oos = args
    from tbt.composer import Symphony
    from tbt.sim import simulate
    row = {"id": sid}
    try:
        tree = json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8"))
        sym = Symphony(tree)
        C, O = panels(sym.tickers())
        W = sym.weights(C)
        start = max(C.index[260], COMMON_START)
        oos = pd.Timestamp(oos)
        kw = dict(exec="next_open", rebalance="on_change", cost_bps=5.0, tax_rate=TAX)
        full = simulate(W, O, C, start=start, **kw)
        g = full.gross.equity
        r = g.pct_change()
        row.update(start=start.date(), oos_start=oos.date(), rebalance=tree.get("rebalance"),
                   corridor=tree.get("rebalance-corridor-width"), n_tickers=len(sym.tickers()),
                   full_gross_sharpe=_sh(r.to_numpy()[1:]), full_net_sharpe=_sh(full.net.equity.pct_change().to_numpy()[1:]),
                   is_days=int((g.index < oos).sum()), oos_days=int((g.index >= oos).sum()))
        if row["is_days"] > 250:
            row["is_gross_sharpe"] = _sh(r[r.index < oos].to_numpy()[1:])
            s_is = simulate(W, O, C, start=start, end=oos - pd.Timedelta(days=1), **kw)
            row["is_net_sharpe"] = _sh(s_is.net.equity.pct_change().to_numpy()[1:])
            row["is_cagr_liq"] = s_is.stats("net")["cagr_liq"]
            row["is_gross_cagr"] = s_is.stats("gross")["cagr"]
        if row["oos_days"] > 60:
            s_o = simulate(W, O, C, start=max(start, oos), **kw)
            so_g, so_n = s_o.stats("gross"), s_o.stats("net")
            row.update(oos_gross_sharpe=_sh(s_o.gross.equity.pct_change().to_numpy()[1:]),
                       oos_net_sharpe=_sh(s_o.net.equity.pct_change().to_numpy()[1:]),
                       oos_gross_cagr=so_g["cagr"], oos_net_cagr=so_n["cagr"], oos_cagr_liq=so_n["cagr_liq"],
                       oos_gross_maxdd=so_g["max_dd"], oos_vol=so_g["vol"])
        row["_ret"] = (r.index.asi8, r.to_numpy(np.float32))
    except Exception as e:  # noqa: BLE001
        row["error"] = f"{type(e).__name__}: {str(e)[:100]}"
    return row


def cmd_run(jobs: int = 8):
    cat = catalog()
    ok = pd.read_csv("output/composer/composer_full_ok.csv")
    todo = [(sid, pd.Timestamp(cat[sid]["last_semantic_update_at"], unit="ms").normalize().isoformat())
            for sid in ok["id"] if cat[sid].get("last_semantic_update_at")]
    print(f"{len(todo)} symphonies", flush=True)
    t0 = time.time()
    rows = []
    with ProcessPoolExecutor(jobs) as ex:
        for i, r in enumerate(ex.map(one, todo, chunksize=2)):
            rows.append(r)
            if (i + 1) % 100 == 0:
                print(f"{i + 1}/{len(todo)} · {time.time() - t0:.0f}s", flush=True)
    cal = pd.read_csv("data/ohlc/SPY.csv", index_col="date", parse_dates=True).loc[COMMON_START:].index
    M = np.full((len(cal), len(rows)), np.nan, np.float32)
    pos = pd.Series(np.arange(len(cal)), index=cal.asi8)
    for j, r in enumerate(rows):
        ret = r.pop("_ret", None)
        if ret is not None:
            ix = pos.reindex(ret[0])
            m = ix.notna().to_numpy()
            M[ix[m].astype(int).to_numpy(), j] = ret[1][m]
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "oos_fix.csv", index=False)
    np.savez_compressed(OUT / "universe_returns.npz", R=M, dates=cal.asi8, ids=np.array(df["id"]))
    print(f"ok {df.get('error', pd.Series(dtype=object)).isna().sum() if 'error' in df else len(df)} of {len(df)} in "
          f"{time.time() - t0:.0f}s", flush=True)


def qqq_stats():
    q = pd.read_csv("data/ohlc/QQQ.csv", index_col="date", parse_dates=True)["close"]
    return q


def liq(total, tax=TAX):
    return total - tax * max(total - 1, 0)


def cmd_report():
    df = pd.read_csv(OUT / "oos_fix.csv")
    old = pd.read_csv("output/composer/oos_decay.csv")
    q = qqq_stats()
    qr = q.pct_change()
    with report("oos_decay_fix"):
        h("0. Sample")
        df = df[df["id"].isin(old["id"])].copy()        # same 1,515 sample as the REPORT
        df = df.merge(old[["id", "net_sharpe", "oos_net_sharpe", "qqq_sharpe", "qqq_oos_sharpe", "n_if", "vol"]]
                      .rename(columns={"net_sharpe": "orig_hist_net_sharpe", "oos_net_sharpe": "orig_oos_net_sharpe",
                                       "qqq_sharpe": "orig_qqq_sharpe", "qqq_oos_sharpe": "orig_qqq_oos_sharpe"}), on="id")
        df = df[df.get("error").isna()] if "error" in df else df
        print(f"symphonies: {len(df)} (REPORT sample: {len(old)})")
        print(f"check against the original: corr(new oos_net_sharpe, original) = "
              f"{df.oos_net_sharpe.corr(df.orig_oos_net_sharpe):.4f} · |diff| median = "
              f"{(df.oos_net_sharpe - df.orig_oos_net_sharpe).abs().median():.4f}")

        def qwin(a, b=None):
            s = q.loc[a:b]
            r = s.pct_change().dropna()
            yrs = (s.index[-1] - s.index[0]).days / 365.25
            tot = s.iloc[-1] / s.iloc[0]
            return pd.Series({"sh": r.mean() / r.std() * np.sqrt(252), "cagr": tot ** (1 / yrs) - 1,
                              "cagr_liq": liq(tot) ** (1 / yrs) - 1})
        qo = df["oos_start"].map(lambda d: tuple(qwin(d))).apply(pd.Series)
        qo.columns = ["q_oos_sh", "q_oos_cagr", "q_oos_cagr_liq"]
        qi = df.apply(lambda r: tuple(qwin(r["start"], pd.Timestamp(r["oos_start"]) - pd.Timedelta(days=1)))
                      if r["is_days"] > 250 else (np.nan,) * 3, axis=1).apply(pd.Series)
        qi.columns = ["q_is_sh", "q_is_cagr", "q_is_cagr_liq"]
        df = pd.concat([df, qo, qi], axis=1)

        h("1. Fraction that beats QQQ in the OOS (after the edit), under each criterion")
        d2 = df[df.oos_days >= 2 * 252]
        rows = []
        for lab, d in ((f"all ({len(df)})", df), (f">= 2 years of OOS ({len(d2)})", d2)):
            rows.append({"sample": lab,
                         "REPORT: Sharpe after tax × QQQ pre-tax": (d.oos_net_sharpe > d.q_oos_sh).mean(),
                         "gross Sharpe × gross QQQ": (d.oos_gross_sharpe > d.q_oos_sh).mean(),
                         "gross CAGR × QQQ": (d.oos_gross_cagr > d.q_oos_cagr).mean(),
                         "liquidated after-tax CAGR × liquidated after-tax QQQ": (d.oos_cagr_liq > d.q_oos_cagr_liq).mean()})
        print(pd.DataFrame(rows).set_index("sample").map("{:.1%}".format).T.to_string())
        print("\nsame calculation over the PRE-edit period (the author's in-sample):")
        di = df[df.is_days > 250]
        print(f"  n={len(di)} · Sharpe after tax × QQQ pre-tax: {(di.is_net_sharpe > di.q_is_sh).mean():.1%} · "
              f"gross × gross: {(di.is_gross_sharpe > di.q_is_sh).mean():.1%} · "
              f"liquidated × liquidated CAGR: {(di.is_cagr_liq > di.q_is_cagr_liq).mean():.1%}")

        h("2. Rank correlation: pre-edit Sharpe × post-edit Sharpe")
        di = df[(df.is_days > 250) & df.oos_gross_sharpe.notna()].copy()
        sp = lambda a, b: a.rank().corr(b.rank())  # noqa: E731
        print(f"n = {len(di)}")
        print(f"REPORT (full window after tax × OOS after tax):           {sp(di.orig_hist_net_sharpe, di.orig_oos_net_sharpe):+.3f}")
        print(f"pre-edit only after tax × OOS after tax:                   {sp(di.is_net_sharpe, di.oos_net_sharpe):+.3f}")
        print(f"pre-edit only gross × OOS gross:                           {sp(di.is_gross_sharpe, di.oos_gross_sharpe):+.3f}")
        di["ex_is"] = di.is_gross_sharpe - di.q_is_sh
        di["ex_oos"] = di.oos_gross_sharpe - di.q_oos_sh
        print(f"excess over QQQ on the same window (gross): pre × post:   {sp(di.ex_is, di.ex_oos):+.3f}")
        # controls for the OOS start date (each window has a different market)
        di["cohort"] = pd.to_datetime(di.oos_start).dt.to_period("Q").astype(str)
        within = di.groupby("cohort").filter(lambda g: len(g) >= 20).groupby("cohort").apply(
            lambda g: pd.Series({"n": len(g), "rho": sp(g.is_gross_sharpe, g.oos_gross_sharpe)}), include_groups=False)
        print(f"within each edit quarter (same OOS window; {len(within)} cohorts with n>=20): "
              f"weighted mean rho = {np.average(within.rho, weights=within.n):+.3f} · median {within.rho.median():+.3f} "
              f"· cohorts with rho > 0: {(within.rho > 0).mean():.0%}")
        print(within.round(3).T.to_string())

        h("3. Deciles of the PRE-edit Sharpe (gross) × post-edit performance")
        di["decile"] = pd.qcut(di.is_gross_sharpe.rank(method="first"), 10, labels=False) + 1
        g = di.groupby("decile").agg(n=("id", "size"), sharpe_pre=("is_gross_sharpe", "median"),
                                    sharpe_post=("oos_gross_sharpe", "median"), qqq_post=("q_oos_sh", "median"),
                                    beats_qqq_sharpe=("ex_oos", lambda s: (s > 0).mean()),
                                    beats_qqq_liq=("id", lambda s: (di.loc[s.index, "oos_cagr_liq"] > di.loc[s.index, "q_oos_cagr_liq"]).mean()))
        print(g.round(3).to_string())

        h("4. Complexity × decay (gross)")
        di["cx"] = pd.cut(di["n_if"], [-1, 5, 20, 60, 200, 1e5], labels=["≤5", "6–20", "21–60", "61–200", ">200"])
        print(di.groupby("cx", observed=True).agg(n=("id", "size"), sharpe_pre=("is_gross_sharpe", "median"),
                                                  sharpe_post=("oos_gross_sharpe", "median"),
                                                  excess_pre=("ex_is", "median"), excess_post=("ex_oos", "median"),
                                                  beats_qqq_post=("ex_oos", lambda s: (s > 0).mean())).round(3).to_string())
        di.to_csv(OUT / "oos_fix_sample.csv", index=False)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "run":
        cmd_run(int(sys.argv[2]) if len(sys.argv) > 2 else 8)
    else:
        cmd_report()
