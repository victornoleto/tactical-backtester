"""Selection bias: how the shortlist and Blend 4 were chosen and what that does to the "OOS".

    python -m audit.method.selection_bias

A. The screening score includes the OOS Sharpe (scripts/composer/composer_screen.py:127).
B. Does the procedure "pick by backtest up to T and trade afterwards" work? (universe, only symphonies
   whose last edit is before T, so the following period is out of the author's sample AND ours)
C. Where Blend 4 ranks among all possible 4-blends of the same candidate set.
D. Robustness to the start year: Blend 4 and Simple S&P 500 × QQQ.
"""
import itertools
import warnings

from audit.infra._common import OUT, h, np, panels, pd, report

from tbt.sim import simulate
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")
SHORT = {"LLhJx8LRrg0HkU7B70ce": "Simple S&P 500", "2cuimtTihBBpJgf7FSis": "Pop Bot", "Jz4pndF9A7Ytw28L6N5M": "Beat V2",
         "XcqkOgXtgLUVKnCtzmMi": "QLD FTLT", "U4MDrI1Gf5YZWOmcDWB2": "Anti-chop"}
BLEND = ["LLhJx8LRrg0HkU7B70ce", "2cuimtTihBBpJgf7FSis", "Jz4pndF9A7Ytw28L6N5M", "XcqkOgXtgLUVKnCtzmMi"]


def sh(r):
    r = r[np.isfinite(r)]
    return r.mean() / r.std(ddof=1) * np.sqrt(252) if len(r) > 20 and r.std() > 0 else np.nan


if __name__ == "__main__":
    with report("selection_bias"):
        h("A. Screening score: with and without the OOS Sharpe")
        df = pd.read_csv("output/composer/composer_screen_all.csv")
        df = df[df["error"].isna()]
        full = pd.to_datetime(df["start"]) <= pd.Timestamp("2012-01-03") + pd.Timedelta(days=10)
        df = df.assign(full_window=full & (df["n_if"] > 0) & (df["net_maxdd"] >= -0.5))
        df = df.drop_duplicates(subset=["net_cagr", "net_sharpe", "rotations_yr"])
        k4 = ["net_sharpe", "net_sortino", "net_calmar", "oos_net_sharpe"]
        k3 = k4[:3]
        df["score_report"] = pd.concat([df[k].rank(pct=True) for k in k4], axis=1).mean(axis=1)
        df["score_no_oos"] = pd.concat([df[k].rank(pct=True) for k in k3], axis=1).mean(axis=1)
        jc = df[df.full_window].copy()
        jc["rank_report"] = jc.score_report.rank(ascending=False).astype(int)
        jc["rank_no_oos"] = jc.score_no_oos.rank(ascending=False).astype(int)
        jc["rank_only_oos"] = jc.oos_net_sharpe.rank(ascending=False)
        print(f"candidates with a full window: {len(jc)}")
        s = jc[jc.id.isin(SHORT)].assign(name=lambda d: d.id.map(SHORT))
        print(s[["name", "net_sharpe", "oos_net_sharpe", "rank_report", "rank_no_oos", "rank_only_oos"]].round(2).to_string(index=False))
        print("\n(the 'historical' Sharpe of this screening also covers 2012 → today, i.e. it includes the OOS period)")
        top10a, top10b = set(jc.nsmallest(10, "rank_report").id), set(jc.nsmallest(10, "rank_no_oos").id)
        print(f"top 10 with OOS in the score × without OOS: {len(top10a & top10b)} in common")
        print(f"Median OOS Sharpe: all {jc.oos_net_sharpe.median():.2f} · REPORT top 10 {jc[jc.id.isin(top10a)].oos_net_sharpe.median():.2f} "
              f"· top 10 without OOS in the score {jc[jc.id.isin(top10b)].oos_net_sharpe.median():.2f}")
        print(f"percentile of the chosen ones' OOS Sharpe within the {len(jc)}: "
              + " · ".join(f"{SHORT[i]} {(jc.oos_net_sharpe < v).mean():.0%}" for i, v in zip(s.id, s.oos_net_sharpe)))

        h("B. Pick by backtest up to T and trade afterwards: does it work? (full universe, gross, close→open)")
        from audit.infra._common import universe_returns
        R = universe_returns()
        meta = pd.read_csv(OUT / "oos_fix.csv").set_index("id")
        meta = meta[meta.get("error").isna()] if "error" in meta else meta
        q = pd.read_csv("data/ohlc/QQQ.csv", index_col="date", parse_dates=True)["close"].pct_change().reindex(R.index)
        vol_ok = (R.std() * np.sqrt(252) >= 0.08)
        rows = []
        for T in pd.to_datetime(["2019-12-31", "2020-12-31", "2021-12-31", "2022-12-31", "2023-12-31", "2024-12-31"]):
            el = meta.index[(pd.to_datetime(meta.oos_start) <= T) & (pd.to_datetime(meta.start) <= T - pd.Timedelta(days=3 * 365))]
            el = [i for i in el if vol_ok.get(i, False)]
            if len(el) < 30:
                rows.append({"T": T.date(), "eligible": len(el)})
                continue
            past = R.loc[:T, el].apply(lambda c: sh(c.to_numpy()))
            fut = R.loc[T + pd.Timedelta(days=1):, el].apply(lambda c: sh(c.to_numpy()))
            fut1 = R.loc[T + pd.Timedelta(days=1):T + pd.Timedelta(days=365), el].apply(lambda c: sh(c.to_numpy()))
            qf = sh(q.loc[T + pd.Timedelta(days=1):].to_numpy())
            top = past.nlargest(max(3, len(el) // 10)).index
            bot = past.nsmallest(max(3, len(el) // 10)).index
            rows.append({"T": T.date(), "eligible": len(el), "rho(past, future)": past.rank().corr(fut.rank()),
                         "past Sharpe top 10%": past[top].median(), "future Sharpe top 10%": fut[top].median(),
                         "future worst 10%": fut[bot].median(), "future all": fut.median(), "QQQ future": qf,
                         "top 10% beats QQQ": (fut[top] > qf).mean(), "all beat QQQ": (fut > qf).mean(),
                         "future 1 year: top 10%": fut1[top].median(), "future 1 year: all": fut1.median()})
        print(pd.DataFrame(rows).round(2).to_string(index=False))
        print("=> read it like this: whoever had the best Sharpe up to T (and was not edited afterwards) returned the following after T ...")

        h("C. Blend 4 among all 4-blends of the candidate set (top 30 of the screening)")
        top = pd.read_csv("output/composer/composer_screen_top.csv")
        rets, oos_dates = {}, {}
        from audit.infra._common import COMPOSER, catalog
        import json
        from tbt.composer import Symphony
        cat = catalog()
        for sid in top["id"]:
            sym = Symphony(json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8")))
            C, O = panels(sym.tickers())
            s = simulate(sym.weights(C), O, C, start="2012-01-03", exec="next_open")
            rets[sid] = s.net.equity.pct_change()
            oos_dates[sid] = pd.Timestamp(cat[sid]["last_semantic_update_at"], unit="ms").normalize()
        RT = pd.DataFrame(rets).dropna()
        cut = pd.Timestamp("2024-03-27")     # Blend's OOS in the REPORT: the most recent edit among the four
        cut = max(oos_dates[i] for i in BLEND)
        print(f"candidates: {RT.shape[1]} · possible 4-blends: {len(list(itertools.combinations(range(RT.shape[1]), 4))):,} · "
              f"Blend 4 OOS cut: {cut.date()}")
        A = RT.to_numpy()
        pre, pos = (RT.index < cut), (RT.index >= cut)
        cols = list(RT.columns)
        idx_b = tuple(sorted(cols.index(i) for i in BLEND))
        res = []
        for combo in itertools.combinations(range(A.shape[1]), 4):
            b = A[:, combo].mean(axis=1)
            res.append((combo, sh(b), sh(b[pre]), sh(b[pos]), (np.cumprod(1 + b) / np.maximum.accumulate(np.cumprod(1 + b)) - 1).min()))
        cm = pd.DataFrame(res, columns=["combo", "sh_full", "sh_pre", "sh_pos", "maxdd"]).set_index("combo")
        me = cm.loc[[idx_b]].iloc[0]
        print(f"Blend 4 (daily mean of the 4 after-tax returns, 2012+): Sharpe {me.sh_full:.2f} · pre-cut {me.sh_pre:.2f} · "
              f"post-cut {me.sh_pos:.2f} · max DD {me.maxdd:.1%}")
        print(f"percentile among all 4-blends: Sharpe 2012+ {(cm.sh_full < me.sh_full).mean():.1%} · "
              f"pre-cut {(cm.sh_pre < me.sh_pre).mean():.1%} · post-cut {(cm.sh_pos < me.sh_pos).mean():.1%} · "
              f"max DD {(cm.maxdd < me.maxdd).mean():.1%}")
        print(f"distribution of the 2012+ Sharpe of the blends: p5 {cm.sh_full.quantile(.05):.2f} · median {cm.sh_full.median():.2f} · "
              f"p95 {cm.sh_full.quantile(.95):.2f} · max {cm.sh_full.max():.2f}")
        print(f"single candidate: median Sharpe 2012+ {RT.apply(lambda c: sh(c.to_numpy())).median():.2f} "
              f"(diversifying the timing helps ANY blend, not just the chosen one)")
        print(f"corr(pre-cut Sharpe, post-cut Sharpe) among blends: {cm.sh_pre.rank().corr(cm.sh_pos.rank()):+.2f}")
        qq = pd.read_csv("data/ohlc/QQQ.csv", index_col="date", parse_dates=True)["close"].pct_change().reindex(RT.index)
        print(f"QQQ: Sharpe 2012+ {sh(qq.to_numpy()):.2f} · post-cut {sh(qq[pos].to_numpy()):.2f} · "
              f"blends with post-cut Sharpe > QQQ: {(cm.sh_pos > sh(qq[pos].to_numpy())).mean():.0%}")

        h("D. Robustness to the start year (close→open, 5 bps, tax; liquidated CAGR; liquidated B&H QQQ)")
        out = []
        for key in ("blend", "simple_sp500"):
            spec = Spec(SPECS[key]["ids"])
            C, O = panels(spec.tickers() | {"QQQ"})
            W = spec(C)
            bw = pd.DataFrame({"QQQ": 1.0}, index=C.index)
            for y in range(2004, 2025):
                st = pd.Timestamp(f"{y}-01-01")
                if st < C.index[260]:
                    continue
                s, b = simulate(W, O, C, start=st, exec="next_open"), simulate(bw, O, C, start=st, exec="close", cost_bps=0)
                n, g, bn, bg = s.stats("net"), s.stats("gross"), b.stats("net"), b.stats("gross")
                out.append({"strategy": SPECS[key]["name"][:14], "start": y, "CAGR liq": n["cagr_liq"], "QQQ liq": bn["cagr_liq"],
                            "diff p.p.": (n["cagr_liq"] - bn["cagr_liq"]) * 100, "Sharpe after tax": n["sharpe"], "QQQ Sharpe": bg["sharpe"],
                            "MaxDD": g["max_dd"], "QQQ MaxDD": bg["max_dd"]})
        o = pd.DataFrame(out)
        for nm, gdf in o.groupby("strategy"):
            print(f"\n{nm}")
            sh_ = gdf.drop(columns="strategy").copy().astype(object)
            for c in ("CAGR liq", "QQQ liq", "MaxDD", "QQQ MaxDD"):
                sh_[c] = gdf[c].map("{:.1%}".format)
            for c in ("diff p.p.", "Sharpe after tax", "QQQ Sharpe"):
                sh_[c] = gdf[c].map("{:+.2f}".format if c == "diff p.p." else "{:.2f}".format)
            print(sh_.to_string(index=False))
            print(f"  start years in which it beats QQQ on liquidated CAGR: {(gdf['diff p.p.'] > 0).mean():.0%} · "
                  f"on Sharpe: {(gdf['Sharpe after tax'] > gdf['QQQ Sharpe']).mean():.0%} · with smaller DD: {(gdf['MaxDD'] > gdf['QQQ MaxDD']).mean():.0%}")
        o.to_csv(OUT / "start_year.csv", index=False)
