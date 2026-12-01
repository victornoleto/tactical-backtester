"""Independent verification of a Composer symphony.

    python -m scripts.composer.verify_composer data/composer/<id>_symphony.json data/composer/etf_prices.csv \
        --composer-bt data/composer/<id>_backtest.json --created 2023-08-13 --edited 2024-03-27
"""
from __future__ import annotations

import argparse
import copy

import numpy as np
import pandas as pd

from tbt.composer import Symphony, composer_backtest_frames
from tbt.engine import backtest
from tbt.metrics import annual_returns
from tbt.report import fmt_table, compare, save_report

COLS = ["cagr", "vol", "sharpe", "max_dd", "calmar", "worst_year", "turnover_yr"]


def first_valid(W, px):
    """First day on which all the tree's indicators exist (no NaN in the warm-up)."""
    need = px.notna().all(axis=1)
    return px.index[need][260]  # ~1 year of warm-up (largest window = 252)


def perturb(sym: Symphony, rng, win_pct=0.2, rsi_pts=5, ret_pct=0.25):
    """Random overrides on every condition: windows ±win_pct, RSI ±rsi_pts, returns ±ret_pct."""
    ov = {}
    for c in sym.conditions():
        o = {}
        for side in ("lhs", "rhs"):
            w = c.get(f"{side}-window-days")
            if w not in (None, "") and int(w) > 1:
                o[f"{side}-window-days"] = max(2, int(round(int(w) * rng.uniform(1 - win_pct, 1 + win_pct))))
        if c.get("rhs-fixed-value?"):
            v = float(c["rhs-val"])
            if c["lhs-fn"] == "relative-strength-index":
                v += rng.uniform(-rsi_pts, rsi_pts)
            else:
                v *= rng.uniform(1 - ret_pct, 1 + ret_pct)
            o["rhs-val"] = v
        ov[c["id"]] = o
    return ov


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("symphony")
    ap.add_argument("prices")
    ap.add_argument("--composer-bt")
    ap.add_argument("--created")
    ap.add_argument("--edited")
    ap.add_argument("--cost", type=float, default=5.0)
    ap.add_argument("--n-perturb", type=int, default=200)
    ap.add_argument("--out", default="output/composer/composer_verify.html")
    a = ap.parse_args(argv)

    px = pd.read_csv(a.prices, index_col="date", parse_dates=True)
    sym = Symphony.load(a.symphony)
    W = sym.weights(px)
    start = first_valid(W, px)
    bt = dict(cost_bps=a.cost, rebalance="threshold", threshold=0.01)
    html = ""

    def R(name, start=start, end=None, w=W, **kw):
        return backtest(px, w, start=start, end=end, name=name, **{**bt, **kw})

    # 1) Check against the official backtest
    if a.composer_bt:
        ceq, cw = composer_backtest_frames(a.composer_bt)
        cw = cw.drop(columns=[c for c in cw if c.startswith("$")])
        common_idx = cw.index.intersection(W.index)
        l1 = (W.reindex(columns=cw.columns, fill_value=0).loc[common_idx] - cw.loc[common_idx]).abs().sum(axis=1)
        mine = R("Reimplementation", start=common_idx[0])
        ce = ceq.loc[common_idx[0]:]
        yrs = (ce.index[-1] - ce.index[0]).days / 365.25
        print(f"Check: allocation equal to Composer's on {(l1 < .05).mean():.2%} of {len(common_idx)} days")
        print(f"  Composer CAGR {(ce.iloc[-1] / ce.iloc[0]) ** (1 / yrs) - 1:.1%} · ours {mine.stats()['cagr']:.1%}")
        html += (f"<h2>Check against Composer</h2><p>Identical allocation on {(l1 < .05).mean():.2%} of "
                 f"{len(common_idx)} days ({common_idx[0].date()} → {common_idx[-1].date()}). Composer CAGR "
                 f"{(ce.iloc[-1] / ce.iloc[0]) ** (1 / yrs) - 1:.1%} vs reimplementation {mine.stats()['cagr']:.1%}.</p>")

    qqq = pd.DataFrame({"QQQ": 1.0}, index=px.index)
    qld = pd.DataFrame({"QLD": 1.0}, index=px.index)

    # 2) Periods
    periods = [("Full", start, None), ("2008–2011 (outside Composer)", start, "2011-12-31"),
               ("2012 → creation", "2012-01-05", a.created)]
    if a.created:
        periods.append(("Creation → last edit", a.created, a.edited))
    if a.edited:
        periods.append(("Actual OOS (after the last edit)", a.edited, None))
    rows = []
    for label, s, e in periods:
        if s is None:
            continue
        for nm, w, kw in ((sym.name, W, {}), ("B&H QQQ", qqq, {"cost_bps": 0}), ("B&H QLD", qld, {"cost_bps": 0})):
            st = R(nm, start=s, end=e, w=w, **kw).stats()
            rows.append({"period": label, "strategy": nm, **{c: st[c] for c in COLS}})
    per = pd.DataFrame(rows)
    show = per.copy()
    for c in ("cagr", "vol", "max_dd", "worst_year"):
        show[c] = show[c].map(lambda v: f"{v:.1%}")
    for c in ("sharpe", "calmar", "turnover_yr"):
        show[c] = show[c].map(lambda v: f"{v:.2f}")
    print("\n" + show.to_string(index=False))
    html += "<h2>By period</h2>" + show.to_html(classes="t", border=0, index=False)

    # 3) Execution: delay and costs
    rows = []
    for d in (1, 2):
        for c in (0, 5, 10, 20):
            st = R("x", delay=d, cost_bps=c).stats()
            oos = R("x", start=a.edited, delay=d, cost_bps=c).stats() if a.edited else {}
            rows.append({"delay": d, "cost_bps": c, "cagr": st["cagr"], "max_dd": st["max_dd"], "sharpe": st["sharpe"],
                         "cagr_oos": oos.get("cagr", np.nan)})
    ex = pd.DataFrame(rows)
    print("\nDelay × cost:\n" + ex.round(3).to_string(index=False))
    html += "<h2>Execution delay × cost</h2><p>delay=1: executes at the signal's close (like Composer); " \
            "delay=2: at the next close.</p>" + ex.round(3).to_html(classes="t", border=0, index=False)

    # 4) Parameter perturbation
    rng = np.random.default_rng(42)
    rows = []
    for i in range(a.n_perturb):
        s2 = Symphony(copy.deepcopy(sym.tree), overrides=perturb(sym, rng))
        w2 = s2.weights(px)
        st = R("p", w=w2).stats()
        st_is = R("p", w=w2, start="2012-01-05", end=a.created).stats() if a.created else {}
        st_oos = R("p", w=w2, start=a.edited).stats() if a.edited else {}
        rows.append({"cagr": st["cagr"], "max_dd": st["max_dd"], "sharpe": st["sharpe"],
                     "cagr_is": st_is.get("cagr", np.nan), "cagr_oos": st_oos.get("cagr", np.nan)})
    pt = pd.DataFrame(rows)
    base = {"cagr": R("b").stats()["cagr"],
            "cagr_is": R("b", start="2012-01-05", end=a.created).stats()["cagr"] if a.created else np.nan,
            "cagr_oos": R("b", start=a.edited).stats()["cagr"] if a.edited else np.nan}
    q = pt.quantile([0.05, 0.25, 0.5, 0.75, 0.95])
    print(f"\nPerturbation ({a.n_perturb} variants: windows ±20%, RSI ±5 pts, return thresholds ±25%)")
    print("original:", {k: round(v, 3) for k, v in base.items()})
    print(q.round(3).to_string())
    print("fraction of the variants that beat the original (full CAGR):", f"{(pt.cagr >= base['cagr']).mean():.1%}")
    html += (f"<h2>Parameter perturbation ({a.n_perturb} variants)</h2><p>Windows ±20%, RSI thresholds ±5 "
             f"points, return thresholds ±25%, all at the same time. Original: full CAGR {base['cagr']:.1%}, "
             f"IS {base['cagr_is']:.1%}, OOS {base['cagr_oos']:.1%}. Variants ≥ original: "
             f"{(pt.cagr >= base['cagr']).mean():.1%}.</p>" + q.round(3).to_html(classes="t", border=0))

    # 5) Annual
    main_r = R(sym.name)
    ann = pd.DataFrame({sym.name: annual_returns(main_r.equity),
                        "QQQ": annual_returns(R("q", w=qqq, cost_bps=0).equity),
                        "QLD": annual_returns(R("q", w=qld, cost_bps=0).equity)})
    print("\nAnnual:\n" + (ann * 100).round(1).to_string())
    html += "<h2>Annual returns (%)</h2>" + (ann * 100).round(1).to_html(classes="t", border=0)

    # time per asset
    alloc = main_r.weights.drop(columns="CASH").mean().sort_values(ascending=False)
    print("\nMean allocation:\n" + (alloc * 100).round(1).to_string())
    html += "<h2>Mean allocation per asset (%)</h2>" + (alloc * 100).round(1).to_frame("weight").to_html(classes="t", border=0)

    results = [main_r, R("B&H QQQ", w=qqq, cost_bps=0), R("B&H QLD", w=qld, cost_bps=0)]
    print("\nReport:", save_report(results, a.out, title=f"Verification: {sym.name}", extra_html=html).resolve())


if __name__ == "__main__":
    main()
