"""Full universe: does the backtest Sharpe survive after the author's edit?

    python -m scripts.composer.composer_screen eval --universe all     # generates composer_screen_full.csv and universe_returns.npz
    python -m scripts.composer.oos_decay

Compares, for each symphony, the period BEFORE the author's last edit (their in-sample) with the period
AFTER (out of sample), always against QQQ over the same window and on the same basis:
  - gross Sharpe × QQQ's gross Sharpe;
  - CAGR liquidated after tax × QQQ liquidated after tax.
The previous version of this script measured the "historical" Sharpe over the whole window (which includes the
future period) and compared the strategy with annual tax against pre-tax QQQ. Both old calculations remain
in the output, marked "old basis", for reference.

Also runs the White Reality Check / Hansen SPA on the universe's daily returns: out of
sample, does the BEST symphony beat QQQ beyond what N trials explain by chance?

Outputs: output/composer/oos_decay.csv, oos_decay_deciles.csv, oos_decay_complexity.csv, oos_decay_summary.json,
reality_check.csv, oos_decay.txt
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from tbt import robust as rb
from tbt.ohlc import load_ohlc
from scripts.composer.composer_screen import universe_ok

OUT = Path("output/composer")
COMMON_START = "2012-01-03"


def spearman(a: pd.Series, b: pd.Series) -> float:
    j = pd.concat([a, b], axis=1).dropna()
    return float(j.iloc[:, 0].rank().corr(j.iloc[:, 1].rank()))


def universe_returns() -> pd.DataFrame:
    z = np.load(OUT / "universe_returns.npz", allow_pickle=True)
    return pd.DataFrame(z["R"].astype(float), index=pd.DatetimeIndex(z["dates"]), columns=z["ids"])


def reality_checks(ok: pd.DataFrame) -> pd.DataFrame:
    R = universe_returns()
    meta = ok.set_index("id")
    R = R[[c for c in R.columns if c in meta.index]]
    q = load_ohlc(["QQQ"], verbose=False)["QQQ"]["close"].pct_change().reindex(R.index)
    tests = [("Authors' in-sample: full 2012 → today window", None),
             ("Edited up to 2022-12-31, evaluated from 2023 onward", "2022-12-31"),
             ("Edited up to 2023-12-31, evaluated from 2024 onward", "2023-12-31"),
             ("Edited up to 2024-12-31, evaluated from 2025 onward", "2024-12-31")]
    rows = []
    for lab, T0 in tests:
        st = pd.to_datetime(meta["start"])
        if T0 is None:
            ids = meta.index[st <= pd.Timestamp(COMMON_START) + pd.Timedelta(days=10)]
            X = R[ids].dropna(how="all")
        else:
            ids = meta.index[(pd.to_datetime(meta["oos_start"]) <= pd.Timestamp(T0)) & (st <= pd.Timestamp(T0))]
            X = R.loc[pd.Timestamp(T0) + pd.Timedelta(days=1):, ids]
        X = X.dropna(axis=1, how="any")
        X = X.loc[:, X.std() * np.sqrt(252) >= 0.08]
        X = X.T.drop_duplicates().T                           # identical remixes
        qq = q.reindex(X.index).fillna(0.0)
        Dm = (X / X.std()).sub(qq / qq.std(), axis=0).to_numpy()
        r = rb.reality_check(Dm)
        sh = X.mean() / X.std() * np.sqrt(252)
        qs = qq.mean() / qq.std() * np.sqrt(252)
        best = X.columns[r.pop("k_best")]
        rows.append({"test": lab, "N": r["N"], "days": r["T"], "Sharpe QQQ": qs, "median Sharpe": sh.median(),
                     "% with Sharpe > QQQ": (sh > qs).mean(), "best Sharpe": sh.max(),
                     "best": str(meta.loc[best, "name"])[:40], "RC p": r["rc_p"], "SPA p": r["spa_p"]})
    return pd.DataFrame(rows).set_index("test")


def main():
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    buf = io.StringIO()

    class Tee:
        def write(self, s):
            sys.__stdout__.write(s)
            buf.write(s)

        def flush(self):
            sys.__stdout__.flush()

    sys.stdout = Tee()
    try:
        ok = universe_ok(5.0)
        df = ok[(ok["vol"] >= 0.08) & ok["oos_start"].notna() & (ok["oos_days"] >= 252) & ok["oos_gross_sharpe"].notna()].copy()
        df["ex_is"] = df["is_gross_sharpe"] - df["q_is_sharpe"]
        df["ex_oos"] = df["oos_gross_sharpe"] - df["q_oos_sharpe"]
        d2 = df[df["oos_days"] >= 2 * 252]
        di = df[(df["is_days"] > 250) & df["is_gross_sharpe"].notna()].copy()
        summ: dict = {"n": len(df), "n_2y": len(d2), "n_pre_post": len(di)}
        print(f"sample: {len(df)} symphonies (>= 5 years, no duplicates, no suspect data, vol >= 8%, >= 1 year "
              f"after the edit) · with >= 2 years of OOS: {len(d2)} · with >= 1 year before the edit: {len(di)}")

        print("\n1. Fraction that beats QQQ AFTER the author's edit (same window)")
        rows = []
        for lab, d in (("all", df), (">= 2 years of OOS", d2)):
            rows.append({"sample": f"{lab} ({len(d)})",
                         "old basis: Sharpe after tax × QQQ pre-tax": (d.oos_net_sharpe > d.q_oos_sharpe).mean(),
                         "gross Sharpe × gross QQQ": (d.oos_gross_sharpe > d.q_oos_sharpe).mean(),
                         "gross CAGR × gross QQQ": (d.oos_gross_cagr > d.q_oos_cagr).mean(),
                         "liquidated after-tax CAGR × liquidated after-tax QQQ": (d.oos_cagr_liq > d.q_oos_cagr_liq).mean()})
        t1 = pd.DataFrame(rows).set_index("sample")
        print(t1.map("{:.1%}".format).T.to_string())
        pre = {"gross Sharpe × gross QQQ": (di.is_gross_sharpe > di.q_is_sharpe).mean(),
               "liquidated after-tax CAGR × liquidated after-tax QQQ": (di.is_cagr_liq > di.q_is_cagr_liq).mean(),
               "old basis: Sharpe after tax × QQQ pre-tax": (di.is_net_sharpe > di.q_is_sharpe).mean()}
        print("same calculation BEFORE the edit (author's in-sample), n =", len(di), "·",
              " · ".join(f"{k}: {v:.1%}" for k, v in pre.items()))
        summ["beats_qqq_post"] = t1.iloc[0].to_dict()
        summ["beats_qqq_post_2y"] = t1.iloc[1].to_dict()
        summ["beats_qqq_pre"] = pre

        print("\n2. Rank correlation: Sharpe before the edit × Sharpe after the edit")
        di["cohort"] = pd.to_datetime(di.oos_start).dt.to_period("Q").astype(str)
        within = di.groupby("cohort").filter(lambda g: len(g) >= 20).groupby("cohort").apply(
            lambda g: pd.Series({"n": len(g), "rho": spearman(g.is_gross_sharpe, g.oos_gross_sharpe)}), include_groups=False)
        cor = {"old basis: full window after tax × OOS after tax": spearman(df.net_sharpe, df.oos_net_sharpe),
               "pre-edit only × post-edit, after tax": spearman(di.is_net_sharpe, di.oos_net_sharpe),
               "pre-edit only × post-edit, gross": spearman(di.is_gross_sharpe, di.oos_gross_sharpe),
               "excess over QQQ on the same window, pre × post": spearman(di.ex_is, di.ex_oos),
               "within each edit quarter (weighted mean)": float(np.average(within.rho, weights=within.n))}
        for k, v in cor.items():
            print(f"  {k:58s} {v:+.3f}")
        print(f"  cohorts (n >= 20): {len(within)} · with negative correlation: {(within.rho < 0).mean():.0%}")
        summ["corr"] = cor
        summ["cohorts_neg"] = float((within.rho < 0).mean())

        print("\n3. Deciles of the gross Sharpe BEFORE the edit × performance AFTER")
        di["decile"] = pd.qcut(di.is_gross_sharpe.rank(method="first"), 10, labels=False) + 1
        di["beats_liq"] = di.oos_cagr_liq > di.q_oos_cagr_liq
        g = di.groupby("decile").agg(n=("id", "size"), sharpe_pre=("is_gross_sharpe", "median"),
                                    sharpe_post=("oos_gross_sharpe", "median"), qqq_post=("q_oos_sharpe", "median"),
                                    beats_qqq_sharpe=("ex_oos", lambda s: (s > 0).mean()),
                                    beats_qqq_cagr_liq=("beats_liq", "mean"), rot=("rotations_yr", "median"))
        print(g.round(3).to_string())

        print("\n4. Complexity (number of conditions) × decay")
        di["cx"] = pd.cut(di["n_if"], [-1, 5, 20, 60, 200, 1e5], labels=["≤5", "6–20", "21–60", "61–200", ">200"])
        cx = di.groupby("cx", observed=True).agg(n=("id", "size"), sharpe_pre=("is_gross_sharpe", "median"),
                                                 sharpe_post=("oos_gross_sharpe", "median"),
                                                 excess_pre=("ex_is", "median"), excess_post=("ex_oos", "median"),
                                                 beats_qqq_sharpe=("ex_oos", lambda s: (s > 0).mean()),
                                                 beats_qqq_cagr_liq=("beats_liq", "mean"))
        print(cx.round(3).to_string())

        print("\n5. Reality Check (White) and SPA (Hansen): does the best symphony beat QQQ on Sharpe beyond chance?")
        rc = reality_checks(ok[ok["vol"] >= 0.08])
        print(rc.round(3).T.to_string())
        print("small p = the best beats QQQ beyond what N trials explain. The in-sample test rejects (the authors")
        print("optimized on that window); the out-of-sample ones say whether ANY held up after being published.")
        rc.to_csv(OUT / "reality_check.csv")

        print("\n6. The best after the edit, with >= 2 years of OOS (candidates to follow, not to trade)")
        best = d2.sort_values("ex_oos", ascending=False).head(12)[
            ["id", "name", "n_if", "tickers", "oos_start", "is_gross_sharpe", "oos_gross_sharpe", "q_oos_sharpe",
             "oos_cagr_liq", "q_oos_cagr_liq", "open_maxdd"]]
        print(best.assign(name=best.name.str.slice(0, 38), tickers=best.tickers.str.slice(0, 34)).round(2).to_string(index=False))
        best.to_csv(OUT / "oos_decay_best.csv", index=False)

        df.to_csv(OUT / "oos_decay.csv", index=False)
        g.to_csv(OUT / "oos_decay_deciles.csv")
        cx.to_csv(OUT / "oos_decay_complexity.csv")
        json.dump(summ, open(OUT / "oos_decay_summary.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    finally:
        sys.stdout = sys.__stdout__
    (OUT / "oos_decay.txt").write_text(buf.getvalue(), encoding="utf-8")


if __name__ == "__main__":
    main()
