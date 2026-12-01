"""Generates the figures of reports/01-full-study.md in reports/figures/.

    python -m scripts.tools.make_report_figs
"""
from __future__ import annotations

import json
import traceback
from pathlib import Path

import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

from tbt.composer import Symphony, composer_backtest_frames
from tbt.data import load_prices
from tbt.engine import run
from tbt.metrics import drawdown
from tbt.ohlc import load_ohlc, load_panels
from tbt.report import INK2, PALETTE, plt
from tbt.sim import simulate
from tbt.strategy import BuyHold, LeverageLadder, SMARegime, VolTarget

FIG = Path("reports/figures")
ROB = Path("output/robust")
D = Path("data/composer")
SID = "baeJiuASyGwMZGYRfQmn"


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / name, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print("ok", name)


def logfmt(ax):
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:g}x"))


def fig01_buyhold():
    p = load_prices()
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    for c, col in zip(["SPY", "QQQ", "QLD", "TQQQ"], PALETTE):
        (p[c] / p[c].iloc[0]).plot(ax=a1, color=col, label=c + " (sim.)")
        drawdown(p[c]).plot(ax=a2, color=col, lw=1)
    logfmt(a1)
    a1.set_title("Buy & hold 1986–2026 (simulated testfol.io series, $1 initial)")
    a1.legend(loc="upper left")
    a2.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    a2.set_title("Drawdown")
    a2.set_xlabel("")
    save(fig, "fig01_buyhold.png")


def fig02_framework():
    p = load_prices()
    strats = [LeverageLadder(), SMARegime(), VolTarget(), BuyHold(asset="QQQ"), BuyHold(asset="TQQQ")]
    fig, ax = plt.subplots(figsize=(11, 5))
    for s, col in zip(strats, PALETTE):
        r = run(s, p, cost_bps=0 if isinstance(s, BuyHold) else 5)
        (r.equity / r.equity.iloc[0]).plot(ax=ax, color=col, label=r.name, lw=1.8 if s is strats[0] else 1.2)
    logfmt(ax)
    ax.set_title("First framework tests (1986–2026, signals on QQQ)")
    ax.legend(loc="upper left")
    ax.set_xlabel("")
    save(fig, "fig02_framework.png")


def fig03_composer_repro():
    ceq, _ = composer_backtest_frames(D / f"{SID}_backtest.json")
    sym = Symphony.load(D / f"{SID}_symphony.json")
    Cf, Of, first = load_panels(sym.tickers())
    C, O, W = Cf.loc[first:], Of.loc[first:], sym.weights(Cf).loc[first:]
    s = simulate(W, O, C, start=ceq.index[0], exec="close", tax_rate=0, **sym.sim_kwargs("close", C.index))
    fig, ax = plt.subplots(figsize=(11, 4.5))
    (ceq / ceq.iloc[0]).plot(ax=ax, color=PALETTE[1], lw=2.4, label="Official Composer backtest")
    (s.gross.equity / s.gross.equity.iloc[0]).plot(ax=ax, color=PALETTE[0], lw=1.2, label="Our reproduction")
    logfmt(ax)
    ax.set_title("QQQ Since Jan 2007: independent reproduction vs Composer (2012–2026)")
    ax.legend(loc="upper left")
    ax.set_xlabel("")
    save(fig, "fig03_composer_repro.png")


def fig04_execution():
    sym = Symphony.load(D / f"{SID}_symphony.json")
    Cf, Of, first = load_panels(sym.tickers())
    C, O, W = Cf.loc[first:], Of.loc[first:], sym.weights(Cf).loc[first:]
    st = C.index[260]
    sims = [
        ("close→close (Composer)", simulate(W, O, C, start=st, exec="close", **sym.sim_kwargs("close", C.index))),
        ("close→open (manual)", simulate(W, O, C, start=st, exec="next_open")),
        ("close→close of the next day", simulate(W.shift(1).fillna(0), O, C, start=st, exec="close",
                                                  rebalance="threshold", min_change=1e-9)),
        ("B&H QQQ", simulate(pd.DataFrame({"QQQ": 1.0}, index=C.index), O, C, start=st, exec="close", cost_bps=0)),
    ]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.5), gridspec_kw={"width_ratios": [2, 1]})
    for (lab, s), col in zip(sims, PALETTE):
        (s.net.equity / s.net.equity.iloc[0]).plot(ax=a1, color=col, label=lab + " [after tax]")
    logfmt(a1)
    a1.set_title("Same rule, different execution times (with 15% tax)")
    a1.legend(loc="upper left", fontsize=8.5)
    a1.set_xlabel("")
    labs = [l for l, _ in sims]
    g = [s.stats("gross")["cagr"] for _, s in sims]
    n = [s.stats("net")["cagr_liq"] for _, s in sims]
    y = np.arange(len(labs))
    a2.barh(y + 0.14, g, 0.26, color=PALETTE[0], label="pre-tax")
    a2.barh(y - 0.14, n, 0.26, color=PALETTE[1], label="after tax (liquidated)")
    a2.set_yticks([])
    for yi, l in zip(y, labs):
        a2.text(0, yi - 0.48, l, fontsize=8.5, color=INK2, va="bottom")
    a2.set_ylim(len(labs) - 0.4, -0.85)
    a2.xaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    for yi, v in zip(y, g):
        a2.text(v + 0.005, yi + 0.14, f"{v:.1%}", va="center", fontsize=8, color=INK2)
    for yi, v in zip(y, n):
        a2.text(v + 0.005, yi - 0.14, f"{v:.1%}", va="center", fontsize=8, color=INK2)
    a2.set_title("CAGR 2008–2026")
    a2.legend(loc="lower right", fontsize=8)
    a2.grid(axis="y", visible=False)
    save(fig, "fig04_execution.png")


def fig05_catalog():
    cat = json.load(open(D / "catalog.json"))
    df = pd.DataFrame([{"nodes": h.get("node_count") or 1, "sharpe": (h.get("stats") or {}).get("sharpe_ratio"),
                        "dd": (h.get("stats") or {}).get("max_drawdown")} for h in cat]).dropna()
    df = df[(df.sharpe.between(-3, 5))]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.2))
    a1.hist(df.sharpe, bins=80, color=PALETTE[0])
    a1.axvline(df.sharpe.median(), color=INK2, ls="--", lw=1)
    a1.set_title(f"OOS Sharpe of the catalog (n={len(df)})")
    a1.set_xlabel("Sharpe (after the author's last edit)")
    a2.scatter(df.nodes, df.sharpe, s=6, alpha=0.35, color=PALETTE[0])
    a2.set_xscale("log")
    a2.set_xlabel("number of tree nodes (complexity, log)")
    a2.set_ylabel("Sharpe OOS")
    a2.set_title("Complexity does not buy Sharpe")
    save(fig, "fig05_catalog.png")


def fig06_screen():
    df = pd.read_csv("output/composer/composer_screen_all.csv")
    df = df[df.error.isna()] if "error" in df else df
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.6))
    a1.scatter(df.close_sharpe, df.open_sharpe, s=10, alpha=0.5, color=PALETTE[0])
    lim = [0, max(df.close_sharpe.max(), df.open_sharpe.max()) + 0.1]
    a1.plot(lim, lim, color=INK2, lw=0.8, ls="--")
    a1.set_xlabel("Sharpe with execution at the close (Composer)")
    a1.set_ylabel("Sharpe with execution at the open (manual)")
    a1.set_title(f"{len(df)} symphonies: execution at the open costs Sharpe")
    a2.hist(df.net_sharpe.dropna(), bins=50, color=PALETTE[0])
    q = load_ohlc(["QQQ"], verbose=False)["QQQ"]["close"].loc["2012-01-03":].pct_change().dropna()
    qs = q.mean() / q.std() * np.sqrt(252)
    a2.axvline(qs, color=PALETTE[1], lw=2, label=f"B&H QQQ ({qs:.2f})")
    a2.set_title("Sharpe after tax, execution close→open (2012–2026)")
    a2.legend()
    save(fig, "fig06_screen.png")


def fig07_shortlist():
    keys = ["simple_sp500", "pop_bot", "beat_v2", "qld_ftlt", "antichop_qld", "qqq_2007", "blend"]
    names = {"simple_sp500": "Simple S&P 500", "pop_bot": "Pop Bot", "beat_v2": "Beat The Market V2",
             "qld_ftlt": "QLD FTLT", "antichop_qld": "Anti-chop QLD", "qqq_2007": "QQQ Since 2007",
             "blend": "Blend 4"}
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    q = None
    for k, col in zip(keys, PALETTE):
        p = ROB / f"{k}_equity.csv"
        if not p.exists():
            continue
        e = pd.read_csv(p, index_col=0, parse_dates=True).loc["2012-01-03":]
        (e.net / e.net.iloc[0]).plot(ax=a1, color=col, label=names[k], lw=2.2 if k == "blend" else 1.2)
        drawdown(e.net).plot(ax=a2, color=col, lw=1.6 if k == "blend" else 0.8)
        q = e.qqq
    if q is not None:
        (q / q.iloc[0]).plot(ax=a1, color="#8a8984", ls="--", label="B&H QQQ")
        drawdown(q).plot(ax=a2, color="#8a8984", ls="--", lw=1)
    logfmt(a1)
    a1.set_title("Shortlist: close→open execution, with 15% tax (2012–2026)")
    a1.legend(loc="upper left", ncol=2, fontsize=9)
    a2.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    a2.set_title("Drawdown (after tax)")
    a2.set_xlabel("")
    save(fig, "fig07_shortlist.png")


def fig08_montecarlo():
    keys = ["simple_sp500", "pop_bot", "beat_v2", "qld_ftlt", "antichop_qld", "qqq_2007", "blend"]
    labels = ["Simple S&P", "Pop Bot", "Beat V2", "QLD FTLT", "Anti-chop", "QQQ 2007", "Blend 4"]
    boot, s20, s120, labs = [], [], [], []
    qb = q20 = q120 = None
    liq = lambda c, y=10: ((1 + c) ** y - 0.15 * np.maximum((1 + c) ** y - 1, 0)) ** (1 / y) - 1  # noqa: E731
    for k, l in zip(keys, labels):
        p = ROB / f"{k}_boot10.csv"
        if not p.exists():
            continue
        b = pd.read_csv(p, header=[0, 1])
        boot.append(b[("strategy after tax", "cagr")].to_numpy())
        qb = liq(b[("QQQ", "cagr")].to_numpy())
        a = pd.read_csv(ROB / f"{k}_synth.csv")
        s20.append(a.cagr_after_tax.to_numpy())
        q20 = a.bench_cagr_after_tax.to_numpy() if q20 is None else q20
        c = pd.read_csv(ROB / f"{k}_synth120.csv")
        s120.append(c.cagr_after_tax.to_numpy())
        q120 = c.bench_cagr_after_tax.to_numpy() if q120 is None else q120
        labs.append(l)
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8), sharey=True)
    for ax, d, ref, tt in ((axes[0], boot, qb, "1) Return bootstrap (ceiling)"),
                           (axes[1], s20, q20, "2) Synthetic, 20-day blocks (floor)"),
                           (axes[2], s120, q120, "3) Synthetic, 120-day blocks")):
        bp = ax.boxplot(d + [ref], tick_labels=labs + ["B&H QQQ"], showfliers=False, patch_artist=True,
                        whis=(5, 95))
        for i, patch in enumerate(bp["boxes"]):
            patch.set_facecolor(PALETTE[i % 8] if i < len(d) else "#cfcdc6")
            patch.set_alpha(0.75)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
        ax.axhline(0, color=INK2, lw=0.8)
        ax.tick_params(axis="x", rotation=40)
        ax.set_title(tt, fontsize=11)
    fig.suptitle("Monte Carlo: 10-year CAGR, strategy and QQQ after tax (box = p25–p75, whisker = p5–p95)", x=0.01,
                 ha="left", fontweight="bold")
    save(fig, "fig08_montecarlo.png")


def fig09_tax():
    p = ROB / "summary.csv"
    if not p.exists():
        return
    res = pd.read_csv(p).set_index("key")
    df = pd.DataFrame({"k": [n.split(" (")[0][:22] for n in res["strategy"]], "pre-tax": res["CAGR"].to_numpy(),
                       "after tax": res["CAGR after tax (liq.)"].to_numpy()})
    e = pd.read_csv(ROB / "blend_equity.csv", index_col=0, parse_dates=True)
    y = (e.index[-1] - e.index[0]).days / 365.25
    tot = e.qqq.iloc[-1] / e.qqq.iloc[0]
    df.loc[len(df)] = ["B&H QQQ (since 2008)", tot ** (1 / y) - 1, (tot - 0.15 * (tot - 1)) ** (1 / y) - 1]
    fig, ax = plt.subplots(figsize=(11, 4))
    x = np.arange(len(df))
    ax.bar(x - 0.2, df["pre-tax"], 0.38, color=PALETTE[0], label="pre-tax")
    ax.bar(x + 0.2, df["after tax"], 0.38, color=PALETTE[1], label="15% tax (annual on the strategy; everything liquidated at the end)")
    for xi, (a, b) in enumerate(zip(df["pre-tax"], df["after tax"])):
        ax.text(xi, max(a, b) + 0.008, f"−{(a - b) * 100:.1f} p.p.", ha="center", fontsize=8.5, color=INK2)
    ax.set_xticks(x, df.k, rotation=20, fontsize=9)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.set_title("Cost of tax on CAGR (full history of each strategy, close→open execution)")
    ax.legend(loc="upper left")
    save(fig, "fig09_tax.png")


def fig10_near_close():
    p = Path("output/robust/near_close.csv")
    if not p.exists():
        return
    t = pd.read_csv(p)
    qqq = t[t.key == "bh_qqq"]["ideal: CAGR after tax (liq.)"].iloc[0]
    t = t[t.key != "bh_qqq"]
    order = ["ideal", "15:45→MOC", "close→open"]
    fig, ax = plt.subplots(figsize=(11, 4.2))
    x = np.arange(len(t))
    w = 0.8 / len(order)
    for i, c in enumerate(order):
        ax.bar(x + (i - 1) * w, t[f"{c}: CAGR after tax (liq.)"], w * 0.92, color=PALETTE[i],
               label={"ideal": "ideal (close→close)"}.get(c, c))
    ax.axhline(qqq, color=INK2, lw=1, ls="--")
    ax.text(len(t) - 0.55, qqq, "B&H QQQ", va="bottom", ha="right", fontsize=8.5, color=INK2)
    ax.set_xticks(x, [n.split(" (")[0][:24] for n in t["strategy"]], rotation=15, fontsize=9)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0))
    ax.set_title("Is execution at the close viable? 15:45 ET signal + MOC order (2016–2026, after tax, liquidated)")
    ax.legend()
    save(fig, "fig10_near_close.png")


def fig11_full_universe():
    p = Path("output/composer/oos_decay.csv")
    if not p.exists():
        return
    df = pd.read_csv(p)
    df = df[df.is_gross_sharpe.notna()]
    g = pd.read_csv("output/composer/oos_decay_deciles.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 4.8))
    a1.scatter(df.is_gross_sharpe.clip(-0.5, 3.5), df.oos_gross_sharpe.clip(-2, 4), s=7, alpha=0.35, color=PALETTE[0])
    a1.plot([-0.5, 3.5], [-0.5, 3.5], color=INK2, lw=0.8, ls="--")
    a1.axhline(df.q_oos_sharpe.median(), color=PALETTE[1], lw=1.5, label="QQQ after the edit (median)")
    a1.set_xlabel("Sharpe BEFORE the author's last edit (2012 → edit)")
    a1.set_ylabel("Sharpe AFTER the edit")
    rc = df.is_gross_sharpe.rank().corr(df.oos_gross_sharpe.rank())
    a1.set_title(f"{len(df)} symphonies: rank correlation = {rc:.2f}")
    a1.legend(loc="upper left")
    x = np.arange(len(g))
    a2.bar(x - 0.27, g.sharpe_pre, 0.26, color=PALETTE[0], label="Sharpe before the edit (median)")
    a2.bar(x, g.sharpe_post, 0.26, color=PALETTE[1], label="Sharpe after the edit (median)")
    a2.bar(x + 0.27, g.qqq_post, 0.26, color="#cfcdc6", label="QQQ on the same window")
    a2.set_xticks(x, [f"D{d}" for d in g.decile])
    a2.set_xlabel("Sharpe decile before the edit (D10 = best)")
    a2.set_title("The better the author's backtest, the worse the result afterwards")
    a2.legend(fontsize=8.5, loc="upper right")
    save(fig, "fig11_full_universe.png")


if __name__ == "__main__":
    for f in [fig01_buyhold, fig02_framework, fig03_composer_repro, fig04_execution, fig05_catalog, fig06_screen,
              fig07_shortlist, fig08_montecarlo, fig09_tax, fig10_near_close, fig11_full_universe]:
        try:
            f()
        except Exception:  # noqa: BLE001
            print("FAILED", f.__name__)
            traceback.print_exc()
