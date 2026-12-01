"""tbt/composer.py against the answer key: the 68 official Composer backtests in cache.

    python -m audit.composer.check_composer_semantics

Each official backtest carries daily weights (tdvm_weights), the curve (dvm_capital) and the days on which
Composer rebalanced (rebalance_days). Variants tested:
  V0  project: panel cut at the 1st common day; RSI = ewm(alpha=1/n) without seed; standard deviation ddof=1
  V1  full panel (each indicator uses the whole history of its own ticker)
  V2  V1 + classic Wilder RSI (seed = simple average of the first n)
  V3  V1 + population standard deviation (ddof=0)
Band: 'rebalance: none' + corridor-width = only rebalances when some weight moves away from the target by more than the band.
"""
import glob
import json
import warnings
from pathlib import Path

from audit.infra._common import COMPOSER, OUT, h, have, np, panels, pd, report

import tbt.composer as qc
from tbt import indicators as ind
from tbt.composer import Symphony, composer_backtest_frames
from tbt.sim import simulate

warnings.filterwarnings("ignore")
_orig_rsi, _orig_fn = ind.rsi, qc._fn


def rsi_wilder(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff().to_numpy(float)
    out = np.full(len(d), np.nan)
    v = np.flatnonzero(~np.isnan(d))
    if len(v) < n:
        return pd.Series(out, s.index)
    i0 = v[0]
    up, dn = np.clip(d, 0, None), np.clip(-d, 0, None)
    au, ad = up[i0:i0 + n].mean(), dn[i0:i0 + n].mean()
    for i in range(i0 + n - 1, len(d)):
        if i > i0 + n - 1:
            x, y = (up[i], dn[i]) if not np.isnan(d[i]) else (0.0, 0.0)
            au, ad = (au * (n - 1) + x) / n, (ad * (n - 1) + y) / n
        out[i] = 100.0 if ad == 0 else 100 - 100 / (1 + au / ad)
    return pd.Series(out, s.index)


def fn_ddof0(name, s, n):
    if name == "standard-deviation-return":
        return s.pct_change().rolling(int(n)).std(ddof=0) * 100
    if name == "standard-deviation-price":
        return s.rolling(int(n)).std(ddof=0)
    return _orig_fn(name, s, n)


def weights(tree, C, variant):
    ind.rsi, qc._fn = _orig_rsi, _orig_fn
    if variant == "V2":
        ind.rsi = rsi_wilder
    if variant == "V3":
        qc._fn = fn_ddof0
    try:
        return Symphony(tree).weights(C)
    finally:
        ind.rsi, qc._fn = _orig_rsi, _orig_fn


def match(W, cw, sl=slice(None)):
    common = cw.index.intersection(W.index)
    common = common[(common >= (sl.start or common[0])) & (common <= (sl.stop or common[-1]))] if len(common) else common
    if len(common) < 20:
        return np.nan, 0
    l1 = (W.reindex(columns=cw.columns, fill_value=0).loc[common] - cw.loc[common]).abs().sum(axis=1)
    return float((l1 < 0.05).mean()), len(common)


with report("check_composer_semantics"):
    rows, band_rows = [], []
    for p in sorted(glob.glob(str(COMPOSER / "*_backtest.json"))):
        sid = Path(p).name.split("_")[0]
        tree = json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8"))
        sym = Symphony(tree)
        if not all(have(t) for t in sym.tickers()):
            continue
        bt = json.load(open(p, encoding="utf-8"))
        ceq, cw = composer_backtest_frames(p)
        cw = cw.drop(columns=[c for c in cw if c.startswith("$")])
        C, O = panels(sym.tickers())
        Cf, Of = panels(sym.tickers(), trim=False)
        Cf, Of = Cf.loc[: C.index[-1]], Of.loc[: C.index[-1]]
        reb, cor = tree.get("rebalance"), tree.get("rebalance-corridor-width")
        r = {"id": sid, "name": tree.get("name", "")[:30], "rebalance": reb, "band": cor,
             "composer starts": ceq.index[0].date(), "common panel starts": C.index[0].date()}
        W = {"V0": weights(tree, C, "V0")}
        for v in ("V1", "V2", "V3"):
            W[v] = weights(tree, Cf, v)
        for v in W:
            r[v], r["days"] = match(W[v], cw)
            a = ceq.index[0]
            r[v + " 1st year"] = match(W[v], cw, slice(a, a + pd.Timedelta(days=365)))[0]
        rows.append(r)

        # ---- HELD weights and rebalance days: the project's band (1%) × the symphony's actual band
        if reb in ("none", "daily"):
            st = max(ceq.index[0], Cf.index[0])
            Wb = W["V1"].loc[st:]
            cdays = pd.DatetimeIndex([pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(d)) for d in bt["rebalance_days"]])
            cdays = cdays[cdays >= st]
            n_days = int((ceq.index >= st).sum())
            cyrs = (ceq.index[-1] - st).days / 365.25
            c_cagr = (ceq.iloc[-1] / ceq.loc[st:].iloc[0]) ** (1 / cyrs) - 1
            br = {"id": sid, "name": r["name"], "rebalance": reb, "band": cor, "days": n_days,
                  "Composer: rebalance days": len(cdays), "Composer CAGR": c_cagr}
            variants = {"project (1% band)": dict(rebalance="threshold", threshold=0.01, min_change=1e-9)}
            if reb == "none" and cor:
                variants["actual band"] = dict(rebalance="threshold", threshold=float(cor), min_change=10.0)
            else:
                variants["truly daily"] = dict(rebalance="threshold", threshold=1e-9, min_change=1e-9)
            for lab, kw in variants.items():
                s = simulate(Wb, Of, Cf, start=st, exec="close", cost_bps=5, tax_rate=0, with_net=False, **kw)
                mine = pd.DatetimeIndex(sorted(set(s.gross.ledger["date"])))
                inter = len(mine.intersection(cdays))
                hw = s.gross.weights.drop(columns="CASH")
                br[f"{lab}: rebalance days"] = len(mine)
                br[f"{lab}: Jaccard days"] = inter / max(1, len(mine.union(cdays)))
                br[f"{lab}: held weights equal"] = match(hw, cw)[0]
                br[f"{lab}: CAGR"] = s.stats("gross")["cagr"]
            band_rows.append(br)

    df = pd.DataFrame(rows)
    df.to_csv(OUT / "composer_semantics.csv", index=False)
    h(f"1. Reproduction of the TARGET allocation on {len(df)} symphonies with an official backtest (% of days with L1 < 0.05)")
    cols = ["V0", "V1", "V2", "V3"]
    print("mean   :", df[cols].mean().map("{:.2%}".format).to_dict())
    print("median :", df[cols].median().map("{:.2%}".format).to_dict())
    print("1st year of the Composer backtest (where the warm-up matters):")
    print("mean   :", df[[c + " 1st year" for c in cols]].mean().map("{:.2%}".format).to_dict())
    for a, b in (("V0", "V1"), ("V1", "V2"), ("V1", "V3")):
        d = df[b] - df[a]
        print(f"{b} × {a}: better on {(d > 0.002).sum()} · worse on {(d < -0.002).sum()} · equal on {(d.abs() <= 0.002).sum()} "
              f"· largest improvement {d.max():+.1%} · largest deterioration {d.min():+.1%}")
    print("\nby rebalance type (mean V1):")
    print(df.groupby(["rebalance", df["band"].fillna(0) > 0])[["V0", "V1"]].agg(["mean", "count"]).round(3).to_string())
    print("\nthe 12 with the largest difference between V0 and V1 (warm-up):")
    df["dV1"] = df["V1"] - df["V0"]
    print(df.reindex(df.dV1.abs().sort_values(ascending=False).index).head(12)[
        ["name", "rebalance", "band", "composer starts", "common panel starts", "V0", "V1", "V2", "V0 1st year", "V1 1st year"]]
        .round(4).to_string(index=False))
    print("\nthe 10 worst reproductions (V1):")
    print(df.sort_values("V1").head(10)[["id", "name", "rebalance", "band", "V0", "V1", "V2", "V3", "days"]].round(4).to_string(index=False))

    b = pd.DataFrame(band_rows)
    b.to_csv(OUT / "composer_band.csv", index=False)
    h("2. Rebalancing band: 'rebalance: none' + corridor-width")
    bn = b[(b.rebalance == "none") & b["actual band: CAGR"].notna()] if "actual band: CAGR" in b else b.iloc[:0]
    if len(bn):
        show = bn[["name", "band", "days", "Composer: rebalance days", "project (1% band): rebalance days",
                   "actual band: rebalance days", "project (1% band): Jaccard days", "actual band: Jaccard days",
                   "project (1% band): held weights equal", "actual band: held weights equal",
                   "Composer CAGR", "project (1% band): CAGR", "actual band: CAGR"]]
        print(show.round(3).to_string(index=False))
        e1 = (bn["project (1% band): CAGR"] - bn["Composer CAGR"]).abs()
        e2 = (bn["actual band: CAGR"] - bn["Composer CAGR"]).abs()
        print(f"\n|our CAGR − Composer CAGR| median: project's 1% band {e1.median():.2%} · actual band {e2.median():.2%}")
        print(f"held weights equal (mean): 1% band {bn['project (1% band): held weights equal'].mean():.1%} · "
              f"actual band {bn['actual band: held weights equal'].mean():.1%}")
        print(f"turnover: rebalance days / Composer (median): 1% band "
              f"{(bn['project (1% band): rebalance days'] / bn['Composer: rebalance days']).median():.2f}× · actual band "
              f"{(bn['actual band: rebalance days'] / bn['Composer: rebalance days']).median():.2f}×")
    h("3. 'rebalance: daily': Composer rebalances EVERY day; the project uses a 1% band")
    bd = b[b.rebalance == "daily"]
    if len(bd):
        print(f"daily symphonies: {len(bd)} · Composer rebalances on {(bd['Composer: rebalance days'] / bd['days']).median():.0%} of days")
        e1 = (bd["project (1% band): CAGR"] - bd["Composer CAGR"])
        e2 = (bd["truly daily: CAGR"] - bd["Composer CAGR"])
        print(f"our CAGR − Composer (median / p5 / p95): 1% band {e1.median():+.2%} / {e1.quantile(.05):+.2%} / {e1.quantile(.95):+.2%}"
              f" · truly daily {e2.median():+.2%} / {e2.quantile(.05):+.2%} / {e2.quantile(.95):+.2%}")
        print(f"held weights equal (mean): 1% band {bd['project (1% band): held weights equal'].mean():.1%} · "
              f"daily {bd['truly daily: held weights equal'].mean():.1%}")
