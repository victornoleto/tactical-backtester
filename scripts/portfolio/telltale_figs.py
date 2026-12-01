"""Figures of the telltale study, for REPORT.md (reports/figures/fig17–fig22). Reads only the CSVs in
output/portfolio/telltale/ (run the other scripts.portfolio.telltale commands first).

    python -m scripts.portfolio.telltale figs
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.ticker as mtick
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

from tbt.report import GRID, INK, INK2, PALETTE, SURFACE, plt
from scripts.portfolio.telltale import ETF0, NAMES, OUT, POL, REAL0, curves, pair_matrix, series

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = PALETTE
GRAY = "#8a8985"
COL = {"blend": BLUE, "blend_lev": ORANGE, "tqqq_ftlt": VIOLET, "yypt": MAGENTA, "bh_qld": YELLOW, "bh_tqqq": RED,
       "blend3x_c": GREEN}
DIV = LinearSegmentedColormap.from_list("div", ["#b3401d", "#eb6834", "#f6c9b3", "#e9e8e3", "#b9d3f2", "#2a78d6", "#12458a"])
FIG = Path("reports/figures")
T = {"level": "level with QQQ", "recon": "before Apr 1999: no real opening prices\n(orders filled at the signal's close)",
     "etf": "Feb 2011: every ETF is real", "ratio": "equity ÷ QQQ equity (log scale)",
     "t1a": "Telltale vs QQQ, 1987–2026: the strategies", "t1b": "Telltale vs QQQ: just holding the leveraged ETF",
     "t1s": "Above 1 = more money than QQQ buy & hold; rising line = winning during that stretch. Pre-tax.",
     "t2": "How often did it end with more money than QQQ?",
     "t2s": "Every rolling window starting on the first trading day of each month, 1987–2026 (worse of the two fill assumptions before 1999). Pre-tax.",
     "hz": "window length", "yr": "years", "win": "% of windows that beat QQQ", "coin": "coin flip",
     "t3": "Every start × end pair: how many times QQQ at the end?", "start": "entry year", "end": "exit year",
     "t3s": "Each dot is one (entry month, exit month) pair, 1987–2026. Blue: ended ahead of QQQ. Orange: behind. Pre-tax.",
     "cb": "final equity ÷ QQQ", "t4": "How much of the historical edge has to survive?",
     "t4s": "Monte Carlo (≈6-month blocks, Apr 1999–2026 sample): chance of ending 10 years ahead of QQQ if only a fraction of the\naverage daily excess return over QQQ keeps existing. The strategy keeps all of its volatility.",
     "keep": "share of the historical excess return that keeps existing", "p10": "chance of beating QQQ over 10 years",
     "ahead": "{:.0f}% of pairs ahead"}


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / name, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("ok", FIG / name)


def xfmt(ax, ticks):
    ax.set_yscale("log")
    ax.set_yticks(ticks)
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:g}x"))
    ax.yaxis.set_minor_formatter(mtick.NullFormatter())


def end_labels(ax, items, min_gap=0.085):
    """Labels at the end of each line, spaced apart (in decades of the log axis)."""
    items = sorted(items, key=lambda t: t[1])
    pos = []
    for _, y, _, _ in items:
        ly = np.log10(y)
        if pos and ly - pos[-1] < min_gap:
            ly = pos[-1] + min_gap
        pos.append(ly)
    for (x, y, text, color), ly in zip(items, pos):
        ax.plot([x], [y], "o", ms=4, color=color, clip_on=False)
        ax.annotate(text, (x, 10 ** ly), xytext=(8, 0), textcoords="offset points", va="center", fontsize=9, color=INK,
                    annotation_clip=False)


def telltale(df, k, start=None):
    s, b = series(df, k, "gross", start), df["QQQ|gross"]
    j = pd.concat([s, b], axis=1).dropna()
    t = j.iloc[:, 0] / j.iloc[:, 1]
    return t / t.iloc[0]


# ---------------------------------------------------------------- 1. telltale curves
def fig_curves(name):
    t = T
    df = curves("opt")
    st = pd.Timestamp("1987-01-13")
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10.5, 8.2), sharex=True, gridspec_kw={"height_ratios": [1.15, 1], "hspace": 0.2})
    for ax, keys, ticks in ((a1, ["blend", "blend_lev"], [0.5, 1, 3, 10, 30, 100, 300]), (a2, ["bh_qld", "bh_tqqq"], [0.01, 0.1, 1, 10])):
        labs = []
        for k in keys:
            s = telltale(df, k, st)
            ax.plot(s.index, s, color=COL[k], lw=1.5)
            labs.append((s.index[-1], s.iloc[-1], f"{NAMES[k]}: {s.iloc[-1]:,.1f}x" if s.iloc[-1] < 10 else f"{NAMES[k]}: {s.iloc[-1]:,.0f}x", COL[k]))
        ax.axhline(1, color=INK, lw=1, ls="--")
        ax.axvspan(st, REAL0, color=GRAY, alpha=0.09, lw=0)
        ax.axvline(ETF0, color=INK2, lw=0.8, ls=":")
        xfmt(ax, ticks)
        end_labels(ax, labs)
        ax.set_ylabel(t["ratio"])
    a1.set_title(t["t1a"])
    a2.set_title(t["t1b"])
    a1.text(pd.Timestamp("1987-06-01"), 200, t["recon"], fontsize=8.5, color=INK2, va="top")
    a1.text(ETF0 + pd.Timedelta(days=90), 0.42, t["etf"], fontsize=8.5, color=INK2, va="bottom")
    a1.text(pd.Timestamp("2026-09-01"), 1.12, t["level"], fontsize=8.5, color=INK2, ha="right")
    a1.set_ylim(0.35, 700)
    a2.set_ylim(0.004, 20)
    a2.set_xlim(st, pd.Timestamp("2026-12-31"))
    fig.text(0.125, 0.045, t["t1s"], fontsize=9, color=INK2)
    save(fig, name)


# ---------------------------------------------------------------- 2. % of windows by horizon
def fig_winrate(name):
    t = T
    r = pd.read_csv(OUT / "windows.csv")
    r = r[(r.benchmark == "QQQ") & (r.basis == "pre-tax") & r["series"].str.startswith("1987")]
    g = r.groupby(["strategy", "years"])["P(strategy > benchmark)"].min().unstack()
    hz = [3, 5, 10, 15, 20, 30]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    x = np.arange(len(hz))
    ends = []
    for k in ["blend_lev", "blend", "tqqq_ftlt", "bh_qld", "bh_tqqq"]:
        y = g.loc[NAMES[k], hz].to_numpy()
        ax.plot(x, y, color=COL[k], lw=2, marker="o", ms=6, mec=SURFACE, mew=1.5, label=NAMES[k], zorder=3)
        ends.append((k, y[-1]))
    for k, off in (("blend", (0, -16)), ("bh_tqqq", (0, 10)), ("bh_qld", (0, -16))):
        y = g.loc[NAMES[k], hz].to_numpy()
        for i in ((0, 2) if k == "blend" else (4, 5)):
            ax.annotate(f"{y[i] * 100:.0f}%", (x[i], y[i]), xytext=off, textcoords="offset points", ha="center", fontsize=9, color=INK)
    ax.axhline(0.5, color=INK2, lw=0.9, ls="--")
    ax.text(3.08, 0.515, t["coin"], fontsize=8.5, color=INK2)
    ax.set_xticks(x, [f"{h} {t['yr']}" for h in hz])
    ax.set_xlim(-0.4, len(hz) - 0.6)
    ax.set_ylim(-0.04, 1.08)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
    ax.set_xlabel(t["hz"])
    ax.set_ylabel(t["win"])
    ax.set_title(t["t2"])
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.3), ncol=5, fontsize=9)
    fig.text(0.125, -0.2, t["t2s"], fontsize=8.5, color=INK2)
    save(fig, name)


# ---------------------------------------------------------------- 3. start × end map
def fig_pairs(name):
    t = T
    df = curves("opt")
    keys = ["blend", "blend_lev", "bh_tqqq"]
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 5.2), sharey=True, gridspec_kw={"wspace": 0.06})
    lim = 3.0
    im = None
    for ax, k in zip(axes, keys):
        M = pair_matrix(series(df, k, "gross", pd.Timestamp("1987-01-13")), df["QQQ|gross"])
        Z = (M.to_numpy() / np.log(2)).T                                # row = end, column = start
        yrs = M.index.year + (M.index.month - 1) / 12
        im = ax.pcolormesh(yrs, yrs, np.clip(Z, -lim, lim), cmap=DIV, vmin=-lim, vmax=lim, shading="nearest", rasterized=True)
        ahead = np.nanmean(Z[np.isfinite(Z)] > 0) * 100
        ax.set_title(NAMES[k], fontsize=11)
        ax.text(0.97, 0.05, t["ahead"].format(ahead), transform=ax.transAxes, ha="right", fontsize=9.5, color=INK)
        ax.plot([yrs[0], yrs[-1]], [yrs[0], yrs[-1]], color=INK2, lw=0.8)
        ax.set_xlabel(t["start"])
        ax.grid(False)
        ax.set_xlim(yrs[0], yrs[-1])
        ax.set_ylim(yrs[0], yrs[-1])
        ax.set_xticks([1990, 2000, 2010, 2020])
    axes[0].set_ylabel(t["end"])
    cb = fig.colorbar(im, ax=axes, fraction=0.025, pad=0.015, ticks=[-3, -2, -1, 0, 1, 2, 3])
    cb.ax.set_yticklabels(["≤ ⅛x", "¼x", "½x", "1x", "2x", "4x", "≥ 8x"])
    cb.set_label(t["cb"])
    cb.outline.set_visible(False)
    fig.suptitle(t["t3"], x=0.125, ha="left", fontweight="bold", fontsize=12.5, color=INK, y=1.0)
    fig.text(0.125, -0.03, t["t3s"], fontsize=9, color=INK2)
    save(fig, name)


# ---------------------------------------------------------------- 4. how much of the edge must survive
def fig_edge(name):
    t = T
    e = pd.read_csv(OUT / "mc_edge.csv")
    e = e[e.years == 10]
    fig, ax = plt.subplots(figsize=(10, 5.6))
    for k in ["blend_lev", "blend", "tqqq_ftlt", "bh_qld", "bh_tqqq"]:
        d = e[e.key == k]
        ax.plot(d["fraction of excess that persists"], d["P(strategy > QQQ)"], color=COL[k], lw=2, marker="o", ms=5, mec=SURFACE,
                mew=1.2, label=NAMES[k])
    ax.axhline(0.5, color=INK2, lw=0.9, ls="--")
    ax.text(1.0, 0.515, T["coin"], fontsize=8.5, color=INK2, ha="right")
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(0, 1.04)
    ax.set_xlabel(t["keep"])
    ax.set_ylabel(t["p10"])
    ax.set_title(t["t4"])
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.3), ncol=5, fontsize=9)
    fig.text(0.125, -0.17, t["t4s"], fontsize=8.5, color=INK2)
    save(fig, name)


# ---------------------------------------------------------------- 5. total portfolio
def fig_port(name="fig21_telltale_portfolio.png"):
    items = [("blend", 0, "55 GDE / 45 RSST core alone", GRAY), ("blend", 25, "+ 25% Blend 4 (no 3x)", BLUE),
             ("blend_lev", 25, "+ 25% leveraged Blend 4", ORANGE), ("blend3x_c", 25, "+ 25% Blend 3x C", GREEN)]
    fig, axes = plt.subplots(2, 1, figsize=(9.5, 9.4), sharex=True, gridspec_kw={"hspace": 0.22})
    for ax, bn in zip(axes, ("QQQ", "SPY")):
        labs = []
        for k, f, lab, col in items:
            d = pd.read_csv(OUT / f"port_{k}_{f}.csv", index_col=0, parse_dates=True)
            s = d["gross"] / d[bn]
            s = s / s.iloc[0]
            ax.plot(s.index, s, color=col, lw=1.5)
            labs.append((s.index[-1], s.iloc[-1], f"{lab}: {s.iloc[-1]:.2f}x", col))
        ax.axhline(1, color=INK, lw=1, ls="--")
        xfmt(ax, [0.5, 0.75, 1, 1.5, 2, 3, 5])
        end_labels(ax, labs, 0.035)
        ax.set_title(f"Total portfolio ÷ {bn}")
        ax.set_ylabel(f"equity ÷ {bn} equity (log scale)")
    fig.text(0.125, 0.04, "Feb/2011–Nov/2026, annual rebalancing, pre-tax. RSST and GDE before launch follow the structural model (section 9.8).",
             fontsize=9, color=INK2)
    save(fig, name)


# ---------------------------------------------------------------- 6. sleeve over time by rule
def fig_rebal(name="fig22_rebalancing.png"):
    pols = ["never", "annual", "annual_tol", "band", "annual_band"]
    h = pd.read_csv(OUT / "rebal_history.csv")
    h = h[(h.key == "blend_lev") & (h["target sleeve"] == 0.25) & (h.band == 0.05) & ~h.contributions].set_index("rule")
    fig, axes = plt.subplots(len(pols), 1, figsize=(10.5, 9.6), sharex=True, gridspec_kw={"hspace": 0.38})
    for ax, p in zip(axes, pols):
        s = pd.read_csv(OUT / f"rebal_sleeve_{p}.csv", index_col=0, parse_dates=True).iloc[:, 0]
        ax.axhspan(0.20, 0.30, color=BLUE, alpha=0.10, lw=0)
        ax.axhline(0.25, color=INK2, lw=0.8, ls="--")
        ax.plot(s.index, s, color=ORANGE, lw=1.3)
        r = h.loc[p]
        ax.set_title((f"{POL[p]}: {r['rebalances/year']:.1f} per year, sleeve between {r['min sleeve'] * 100:.0f}% and "
                      f"{r['max sleeve'] * 100:.0f}%, return after tax {r['CAGR after tax (liq.)'] * 100:.1f}% p.a., max drawdown "
                      f"{r['Max DD after tax'] * 100:.0f}%").replace("-", "−"), fontsize=10)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(1.0, decimals=0))
        ax.set_ylim(0.1, 0.8 if p == "never" else 0.4)
        ax.set_yticks([0.2, 0.4, 0.6, 0.8] if p == "never" else [0.2, 0.25, 0.3, 0.4])
    fig.suptitle("Sleeve weight (leveraged Blend 4, 25% target) under each rebalancing rule", x=0.125, ha="left",
                 fontweight="bold", fontsize=12.5, color=INK, y=0.94)
    fig.text(0.125, 0.06, "55 GDE / 45 RSST core, Feb/2011–Nov/2026, no contributions. Shaded band: 20% to 30%.", fontsize=9, color=INK2)
    save(fig, name)


def make_all():
    fig_curves("fig17_telltale_curves.png")
    fig_winrate("fig18_telltale_windows.png")
    fig_pairs("fig19_telltale_start_end.png")
    fig_edge("fig20_telltale_edge.png")
    fig_port()
    fig_rebal()


if __name__ == "__main__":
    make_all()
