"""Composer symphony executed manually: signal at the close, order at the next open, after tax.

    python -m scripts.composer.composer_manual baeJiuASyGwMZGYRfQmn --is-end 2019-12-31

Scenarios (all pre-tax and after tax):
  1. As is          : execution at the close, 1% band (= Composer)
  2. Manual (open)  : signal at the close, order at the open of t+1, rebalance only when the target changes
  3. Adjusted       : greedy simplification by condition ablation chosen in-sample only
                      (up to --is-end) and validated out of sample
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd

from tbt.composer import Symphony, composer_backtest_frames
from tbt.ohlc import load_panels
from tbt.sim import simulate
from tbt.simreport import save_sim_report, sim_table, t_html

D = Path("data/composer")


def sharpe(eq: pd.Series) -> float:
    r = eq.pct_change().dropna()
    return float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else np.nan


def cagr(eq: pd.Series) -> float:
    y = (eq.index[-1] - eq.index[0]).days / 365.25
    return float((eq.iloc[-1] / eq.iloc[0]) ** (1 / y) - 1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("symphony_id")
    ap.add_argument("--is-end", default="2019-12-31")
    ap.add_argument("--cost", type=float, default=5.0)
    ap.add_argument("--start")
    a = ap.parse_args(argv)
    sid = a.symphony_id
    Path("output/composer").mkdir(parents=True, exist_ok=True)

    sym = Symphony.load(D / f"{sid}_symphony.json")
    # Indicators with the full history of each ticker; the panels are only cut afterwards.
    Cf, Of, first = load_panels(sym.tickers(), verbose=True)
    C, O = Cf.loc[first:], Of.loc[first:]                # period in which all tickers exist
    start = a.start or C.index[260]
    W = sym.weights(Cf).loc[first:]
    cost = a.cost
    html = ""

    # check against Composer using the OHLC data (Alpaca + yfinance)
    btp = D / f"{sid}_backtest.json"
    if btp.exists():
        ceq, cw = composer_backtest_frames(btp)
        cw = cw.drop(columns=[c for c in cw if c.startswith("$")])
        common_idx = cw.index.intersection(W.index)
        l1 = (W.reindex(columns=cw.columns, fill_value=0).loc[common_idx] - cw.loc[common_idx]).abs().sum(axis=1)
        match = (l1 < 0.05).mean()
        rep = simulate(W, O, C, start=common_idx[0], exec="close", rebalance="threshold", cost_bps=cost, tax_rate=0, min_change=1e-9)
        ce = ceq.loc[common_idx[0]:]
        msg = (f"Allocation equal to Composer's on {match:.2%} of {len(common_idx)} days; CAGR {common_idx[0].date()}→: "
               f"Composer {cagr(ce):.1%} · reproduction {cagr(rep.gross.equity):.1%}")
        print(msg)
        html += f"<h2>Check against Composer</h2><p>{msg}</p>"

    common = dict(start=start, cost_bps=cost)
    s_asis = simulate(W, O, C, exec="close", rebalance="threshold", min_change=1e-9, name="1. As is (close, 1% band)", **common)
    s_open = simulate(W, O, C, exec="next_open", rebalance="on_change", name="2. Manual (close→open)", **common)
    s_open_t = simulate(W, O, C, exec="next_open", rebalance="threshold",
                        name="2b. Manual (close→open, 1% band)", **common)

    # ---- greedy in-sample ablation
    def evaluate(ov, s=start, e=None):
        w = Symphony(sym.tree, overrides=ov).weights(Cf).loc[first:]
        r = simulate(w, O, C, start=s, end=e, exec="next_open", rebalance="on_change", cost_bps=cost, tax_rate=0)
        return r.gross.equity

    ov: dict = {}
    base_is = sharpe(evaluate(ov, e=a.is_end))
    log = [{"step": 0, "change": "original", "active conditions": len(sym.if_nodes()),
            "Sharpe IS": base_is, "Sharpe OOS": sharpe(evaluate(ov, s=a.is_end))}]
    step = 0
    while True:
        best = None
        cur = Symphony(sym.tree, overrides=ov)
        for n in cur.if_nodes():
            for f, lab in ((0, "always YES"), (-1, "always NO")):
                trial = copy.deepcopy(ov)
                trial.setdefault(n["id"], {})["force"] = f
                sh = sharpe(evaluate(trial, e=a.is_end))
                # accept if it improves, or if it worsens by < 0.02 (simplifies at no relevant cost)
                if sh >= base_is - 0.02 and (best is None or sh > best[0]):
                    best = (sh, trial, f"{cur.describe_if(n)} → {lab}")
        if best is None:
            break
        step += 1
        base_is, ov = best[0], best[1]
        n_active = len(Symphony(sym.tree, overrides=ov).if_nodes())
        log.append({"step": step, "change": best[2], "active conditions": n_active, "Sharpe IS": base_is,
                    "Sharpe OOS": sharpe(evaluate(ov, s=a.is_end))})
        print(f"step {step}: {best[2]} | active {n_active} | Sharpe IS {base_is:.3f}")
    abl = pd.DataFrame(log)
    W_adj = Symphony(sym.tree, overrides=ov).weights(Cf).loc[first:]
    s_adj = simulate(W_adj, O, C, exec="next_open", rebalance="on_change",
                     name="3. Simplified (experiment, close→open)", **common)
    json.dump(ov, open(f"output/composer/{sid}_adjusted_overrides.json", "w"), indent=1)

    # benchmarks
    bh = [simulate(pd.DataFrame({t: 1.0}, index=C.index), O, C, exec="close", name=f"B&H {t}", **common)
          for t in ("QQQ", "QLD") if t in C]

    sims = [s_asis, s_open, s_open_t, s_adj] + bh
    print("\n" + sim_table(sims).to_string())

    # periods
    rows = []
    for lab, s, e in (("IS", start, a.is_end), ("OOS", a.is_end, None)):
        for sm, w, ex, rb in ((s_asis.name, W, "close", "threshold"), (s_open.name, W, "next_open", "on_change"),
                              (s_adj.name, W_adj, "next_open", "on_change")):
            r = simulate(w, O, C, start=s, end=e, exec=ex, rebalance=rb, cost_bps=cost, name=sm)
            g, n = r.stats("gross"), r.stats("net")
            rows.append({"period": lab, "scenario": sm, "CAGR": f"{g['cagr']:.1%}", "CAGR after tax (liq.)": f"{n['cagr_liq']:.1%}",
                         "Sharpe": f"{g['sharpe']:.2f}", "Max DD": f"{g['max_dd']:.1%}"})
    per = pd.DataFrame(rows)
    print("\n" + per.to_string(index=False))

    abl_show = abl.copy()
    abl_show[["Sharpe IS", "Sharpe OOS"]] = abl_show[["Sharpe IS", "Sharpe OOS"]].round(3)
    print("\n" + abl_show.to_string(index=False))
    html += (f"<h2>By period (IS up to {a.is_end}, OOS afterwards)</h2>" + t_html(per, index=False) +
             "<h2>Adjustment: greedy simplification (chosen in-sample only, execution close→open)</h2>"
             "<p>At each step, pins to one branch the condition whose removal most improves (or worsens by less than 0.02) the "
             "in-sample Sharpe. The OOS column is only observed, never used in the choice.</p>" + t_html(abl_show, index=False))

    for s in sims[:4]:
        s.net.ledger.to_csv(f"output/composer/{sid}_{s.name.split('.')[0]}_orders.csv", index=False)
    out = save_sim_report(sims, f"output/composer/{sid}_manual.html", title=f"{sym.name}: manual execution + tax",
                          extra_html=html, main=1)
    print("\nReport:", out.resolve())


if __name__ == "__main__":
    main()
