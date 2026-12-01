"""Grid search with in-sample / out-of-sample validation (and optional walk-forward).

Example:
    python -m scripts.tools.optimize -s sma_regime -g n=100,150,200,250 -g enter_band=0,0.02,0.04 \
        -g exit_band=0,0.02,0.04 --sort calmar --split 2010-12-31 --wf
"""
from __future__ import annotations

import argparse
import os

from tbt import load_prices
from tbt.optimize import _py, split_test, walk_forward
from tbt.report import plt, plot_heatmap, save_report, _png
from tbt.engine import run
from tbt.strategy import STRATEGIES, BuyHold
from scripts.tools.run import parse_params, parse_value


def parse_grid(items) -> dict:
    g = {}
    for it in items or []:
        k, v = it.split("=", 1)
        g[k.strip()] = [parse_value(x.strip()) for x in v.split(",")]
    return g


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", "-s", required=True)
    ap.add_argument("--grid", "-g", action="append", required=True, help="k=v1,v2,... (repeatable)")
    ap.add_argument("--fixed", "-p", action="append", help="fixed parameters k=v")
    ap.add_argument("--sort", default="calmar")
    ap.add_argument("--split", default="2010-12-31")
    ap.add_argument("--cost", type=float, default=5.0)
    ap.add_argument("--cash-rate", type=float, default=0.0)
    ap.add_argument("--delay", type=int, default=1)
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--wf", action="store_true", help="runs walk-forward")
    ap.add_argument("--train-years", type=int, default=10)
    ap.add_argument("--test-years", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=-1)
    a = ap.parse_args(argv)

    prices = load_prices()
    cls = STRATEGIES[a.strategy]
    grid = parse_grid(a.grid)
    for k, v in parse_params(a.fixed).items():
        grid[k] = [v]
    bt = dict(cost_bps=a.cost, cash_rate=a.cash_rate, delay=a.delay)

    df = split_test(cls, grid, prices, split=a.split, sort=a.sort, n_jobs=a.jobs, **bt)
    varying = [k for k, v in grid.items() if len(v) > 1]
    cols = varying + [f"{m}_{w}" for m in ("cagr", "max_dd", "sharpe", a.sort) for w in ("is", "oos")]
    cols = list(dict.fromkeys(cols))
    print(f"{len(df)} combinations · sorted by  {a.sort}_is · split {a.split}")
    print(f"IS×OOS rank correlation ({a.sort}): {df.attrs['rank_corr']:.2f}  (near 0 = overfitting)\n")
    print(df[cols].head(a.top).round(3).to_string(index=False))

    tag = f"{a.strategy}_opt"
    os.makedirs("output/tools", exist_ok=True)
    df.to_csv(f"output/tools/{tag}.csv", index=False)
    extra = f"<h2>Top {a.top} in-sample (rank corr IS×OOS = {df.attrs['rank_corr']:.2f})</h2>"
    extra += df[cols].head(a.top).round(3).to_html(classes="t", border=0, index=False)
    if len(varying) >= 2:
        x, y = varying[0], varying[1]
        for w in ("is", "oos"):
            fig, ax = plt.subplots(figsize=(1 + 0.9 * len(grid[x]), 1 + 0.55 * len(grid[y])))
            plot_heatmap(df, x, y, f"{a.sort}_{w}", ax)
            extra += f'<img src="data:image/png;base64,{_png(fig)}">'

    best = {k: _py(df.at[0, k]) for k in grid}
    print("\nBest in-sample:", best)
    hind = f"{cls(**best).name} [best IS]"
    results = [run(cls(**best), prices, start=a.split, name=hind, **bt)]
    title = f"{cls.__name__}: best IS applied OOS"
    if a.wf:
        wf, choices = walk_forward(cls, grid, prices, train_years=a.train_years, test_years=a.test_years,
                                   sort=a.sort, n_jobs=a.jobs, **bt)
        print("\nWalk-forward:\n", choices.to_string(index=False))
        s = wf.stats()
        print(f"WF OOS: CAGR {s['cagr']:.1%}  MaxDD {s['max_dd']:.1%}  Sharpe {s['sharpe']:.2f}")
        results.append(run(cls(**best), prices, start=wf.equity.index[0], name=hind + " (hindsight)", **bt))
        results = [wf] + results[1:]
        title = f"{cls.__name__}: walk-forward"
        extra += "<h2>Walk-forward: parameters per window</h2>" + choices.to_html(classes="t", border=0, index=False)
    start = results[0].equity.index[0]
    for b in ("QQQ", "QLD", "TQQQ"):
        results.append(run(BuyHold(asset=b), prices, start=start, cost_bps=0))
    print("\nReport:", save_report(results, f"output/tools/{tag}.html", title=title, extra_html=extra).resolve())


if __name__ == "__main__":
    main()
