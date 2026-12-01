"""Report for the 55 GDE / 45 RSST core + M4UX sleeve: sleeve sweep (0 to 100%), curves, telltale,
rolling windows, Monte Carlo and rules. Writes output/portfolio/m4ux/REPORT.md and the figures to reports/figures/.

    uv run python -m scripts.portfolio.portfolio_m4ux_report
"""
from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from tbt import portfolio as pf
from tbt.robust import stationary_idx
from scripts.portfolio import portfolio_m4ux as cm
from scripts.blend4 import m4ux
from scripts.blend4 import optimize_blend4 as m

warnings.filterwarnings("ignore")
OUT = cm.OUT
FIG = Path("reports/figures")
REL = "../../../reports/figures/"          # figure path as seen from output/portfolio/m4ux/REPORT.md
FS = [round(x, 1) for x in np.arange(0, 1.01, 0.1)]
AZ, VM, CZ = "#0072B2", "#D55E00", "0.55"          # blue, vermilion (color-blind safe) and reference gray
CRISES = {"1990": ("1990-07-16", "1990-10-11"), "1998": ("1998-07-17", "1998-10-08"), "2000–02": ("2000-03-24", "2002-10-09"),
          "2007–09": ("2007-10-09", "2009-03-09"), "2018": ("2018-09-20", "2018-12-24"), "Covid 2020": ("2020-02-19", "2020-03-23"),
          "2022": ("2021-11-19", "2022-12-28"), "2025": ("2025-02-19", "2025-04-08")}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": 0.25, "figure.dpi": 130, "savefig.bbox": "tight"})


# ---------------------------------------------------------------- formatting
def pc(x, d=1):
    return "n/a" if x is None or not np.isfinite(x) else f"{x * 100:.{d}f}%".replace("-", "−")


def nm(x, d=2):
    return "n/a" if x is None or not np.isfinite(x) else f"{x:.{d}f}".replace("-", "−")


def usd(x):
    if x >= 1e9:
        return f"{x / 1e9:.2f}B"
    if x >= 1e6:
        return f"{x / 1e6:.1f}M"
    return f"{x / 1e3:.0f}k"


def tab(head, rows, align=None):
    align = align or ["---"] + ["---:"] * (len(head) - 1)
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "|".join(align) + "|"] + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def lab(f):
    return f"{int(round(f * 100))}%"


def kw(f, transfer="band"):
    return dict(f=f) if f in (0.0, 1.0) else dict(f=f, contrib_mode="balance", transfer=transfer)


def unit_r(r):
    return r.unit.pct_change().dropna()


def bh(P, t, start=m4ux.START, end=None):
    """Just hold one ETF, with the same contributions (tax only on liquidation)."""
    dl = P["dl"]
    Q = {**P, "W": np.ones((len(P["idx"]), 1)), "O": dl.O[[t]].to_numpy(float), "C": dl.C[[t]].to_numpy(float)}
    return cm.run(Q, start, end, f=1.0)


# ---------------------------------------------------------------- 1. sleeve sweep
def sweep(P):
    rf = P["rf"]
    runs = {f: cm.run(P, m4ux.START, **kw(f)) for f in FS}
    T = pd.DataFrame({f: cm.measures(r, rf) for f, r in runs.items()}).T
    for f in FS:
        if 0 < f:
            b = m.bootstrap(unit_r(runs[f]), unit_r(runs[0.0]), rf)
            T.loc[f, ["bs_sharpe", "bs_drawdown", "bs_accept"]] = [b["bs_p_sh"], b["bs_p_dd"], b["bs_p_accept"]]
        if 0 < f < 1:
            a = cm.measures(cm.run(P, m4ux.START, **kw(f, "annual")), rf)
            T.loc[f, ["annual_irr", "annual_drawdown", "annual_sleeve_max"]] = [a["irr"], a["drawdown"], a["sleeve_max"]]
        for ini in ("2000-01-03", "2011-02-23"):
            x = cm.measures(cm.run(P, ini, **kw(f)), rf)
            T.loc[f, [f"{ini[:4]}_irr", f"{ini[:4]}_sharpe", f"{ini[:4]}_drawdown"]] = [x["irr"], x["sharpe"], x["drawdown"]]
        u = runs[f].unit
        for c, (a, z) in CRISES.items():
            s = u.loc[a:z]
            T.loc[f, f"q_{c}"] = s.iloc[-1] / s.iloc[0] - 1
    J = {}
    for f in FS:
        d = pd.DataFrame([cm.measures(cm.run(P, f"{y}-01-01", f"{y + 9}-12-31", **kw(f)), rf) for y in range(1988, 2017)],
                         index=range(1988, 2017))
        J[f] = d
        T.loc[f, ["j10_irr_med", "j10_irr_worst", "j10_drawdown_med", "j10_drawdown_worst", "j10_final_med", "j10_final_worst"]] = [
            d.irr.median(), d.irr.min(), d.drawdown.median(), d.drawdown.min(), d["final"].median(), d["final"].min()]
        if f > 0:
            T.loc[f, "j10_wins"] = float((d.irr > J[0.0].irr).mean())
    T.index.name = "sleeve"
    T.to_csv(OUT / "sweep_sleeve.csv")
    pd.concat(J).to_csv(OUT / "sweep_windows_10y.csv")
    return runs, T, J


# ---------------------------------------------------------------- 2. Monte Carlo with contributions
def monte_carlo(rc: pd.Series, rs: pd.Series, *, years, block, shift=0.0, paths=3000, seed=0, band=0.05, initial=10_000.0,
                contrib=1_000.0) -> pd.DataFrame:
    """Resamples in blocks the daily returns of the core and of M4UX TOGETHER and rebuilds the portfolio with a contribution every
    21 trading days (to the bucket below target) and band transfer. The returns are already net of each
    side's tax; the transfer pays no extra tax here. shift: daily return taken from M4UX (scenario)."""
    R = pd.concat([rc, rs], axis=1).dropna().to_numpy()
    rng = np.random.default_rng(seed)
    L = years * 252
    IX = np.stack([stationary_idx(len(R), L, block, rng) for _ in range(paths)])
    GC, GS = 1 + R[IX, 0], 1 + R[IX, 1] - shift
    out, base = [], None
    for f in FS:
        c, s = np.full(paths, initial * (1 - f)), np.full(paths, initial * f)
        unit, peak, mdd = np.ones(paths), np.ones(paths), np.zeros(paths)
        for t in range(L):
            prev = c + s
            c, s = c * GC[:, t], s * GS[:, t]
            unit *= (c + s) / prev
            peak = np.maximum(peak, unit)
            mdd = np.minimum(mdd, unit / peak - 1)
            if t % 21 == 20:
                if f <= 0:
                    c = c + contrib
                elif f >= 1:
                    s = s + contrib
                else:
                    tot = c + s + contrib
                    ds, dc = np.clip(f * tot - s, 0, None), np.clip((1 - f) * tot - c, 0, None)
                    a = contrib * ds / (ds + dc)
                    s, c = s + a, c + contrib - a
            if 0 < f < 1:
                tot = c + s
                x = np.where(np.abs(s / tot - f) > band, s - f * tot, 0.0)
                s, c = s - x, c + x
        fin = c + s
        if f == 0:
            base = fin
        out.append(pd.DataFrame({"f": f, "final": fin, "drawdown": mdd, "wins": fin > base}))
    return pd.concat(out, ignore_index=True)


def summarize_mc(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby("f")
    return pd.DataFrame({"p5": g.final.quantile(.05), "p25": g.final.quantile(.25), "p50": g.final.median(),
                         "p75": g.final.quantile(.75), "p95": g.final.quantile(.95), "drawdown_med": g.drawdown.median(),
                         "drawdown_p5": g.drawdown.quantile(.05), "p_dd40": g.drawdown.apply(lambda s: (s < -0.40).mean()),
                         "p_wins": g.wins.mean()})


def run_mc(runs):
    rc, rs = unit_r(runs[0.0]), unit_r(runs[1.0])
    edge = float((rs - rc).mean())
    cen = {"historical": 0.0, "half the edge": edge / 2, "no edge": edge}
    res = {}
    for name, sh in cen.items():
        for years in (10, 20):
            res[(name, years, 20)] = summarize_mc(monte_carlo(rc, rs, years=years, block=20, shift=sh))
    for years in (10, 20):
        res[("historical", years, 120)] = summarize_mc(monte_carlo(rc, rs, years=years, block=120, seed=1))
    M = pd.concat(res, names=["scenario", "years", "block"])
    M.to_csv(OUT / "monte_carlo.csv")
    return M, edge


# ---------------------------------------------------------------- 3. figures
DY = {"÷ QQQ only": 7, "÷ GDE/RSST only": -7, "M4UX ÷ QQQ": 7, "M4UX ÷ GDE/RSST": -7, "GDE/RSST only": 7, "QQQ only": -7,
      "annual adjustment": 8, "5 p.p. band": -8}


def fim(ax, s, txt, color, dy=0):
    dy = DY.get(txt, dy)
    ax.annotate(txt, (s.index[-1], s.iloc[-1]), xytext=(6, dy), textcoords="offset points", va="center", fontsize=9, color="0.15")


def figures(P, runs, T, J, M):
    FIG.mkdir(parents=True, exist_ok=True)
    core, r20, full = runs[0.0], runs[0.2], runs[1.0]
    qqq, spy = bh(P, "QQQ"), bh(P, "SPY")
    x = [f * 100 for f in FS]

    # F1: sweep
    fig, ax = plt.subplots(1, 4, figsize=(13, 3.6))
    for a, col, tit, fmt in ((ax[0], "irr", "IRR per year", 100), (ax[1], "sharpe", "Sharpe", 1), (ax[2], "drawdown", "Max drawdown", 100),
                             (ax[3], "worst_year", "Worst year", 100)):
        a.plot(x, T[col] * fmt, "-o", color=AZ, lw=2, ms=6, label="1988–2026")
        if col != "worst_year":
            a.plot(x, T[f"2000_{col}"] * fmt, "--s", color=VM, lw=1.6, ms=5, label="2000–2026")
        a.set_title(tit, loc="left"); a.set_xlabel("target M4UX sleeve (%)"); a.set_xticks(x[::2])
    ax[0].legend(frameon=False)
    fig.suptitle("M4UX sleeve from 0% to 100% (circle and solid line: since 1988; square and dashed: since 2000)", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "m4ux_f01_sweep.png"); plt.close(fig)

    # F2: risk × return
    fig, a = plt.subplots(figsize=(7.5, 5))
    a.plot(-T.drawdown * 100, T.irr * 100, "-o", color=AZ, lw=1.5, ms=7)
    for f in FS:
        a.annotate(lab(f), (-T.drawdown[f] * 100, T.irr[f] * 100), xytext=(6, -3), textcoords="offset points", fontsize=9)
    a.set_xlabel("max drawdown (%)"); a.set_ylabel("IRR per year (%)")
    a.set_title("Return × drawdown for each sleeve (label = target sleeve), 1988–2026", loc="left")
    fig.savefig(FIG / "m4ux_f02_risk_return.png"); plt.close(fig)

    # F3: equity
    fig, a = plt.subplots(figsize=(11, 5.5))
    for r, ls, lw, c, t in ((core, "-", 3, CZ, "GDE/RSST only"), (r20, "-", 1.8, AZ, "20% M4UX"), (full, "--", 1.6, VM, "100% M4UX"),
                            (qqq, ":", 1.6, "0.2", "QQQ only")):
        a.plot(r.equity, ls, lw=lw, color=c, label=t); fim(a, r.equity, t, c)
    a.set_yscale("log"); a.legend(frameon=False); a.set_ylabel("equity (US$, log scale)")
    a.set_title("10,000 initial + 1,000 per month, after tax", loc="left"); a.margins(x=0.09)
    fig.savefig(FIG / "m4ux_f03_equity.png"); plt.close(fig)

    # F4: drawdowns (small multiples, same scale)
    fig, ax = plt.subplots(4, 1, figsize=(11, 8), sharex=True, sharey=True)
    for a, (r, t, c) in zip(ax, ((core, "GDE/RSST only", CZ), (r20, "20% M4UX", AZ), (full, "100% M4UX", VM), (qqq, "QQQ only", "0.2"))):
        d = r.unit / r.unit.cummax() - 1
        a.fill_between(d.index, d * 100, 0, color=c, lw=0)
        a.set_title(f"{t}: worst drawdown {pc(d.min(), 0)}", loc="left", fontsize=10); a.set_ylabel("%")
    fig.suptitle("Drawdown from peak (unit, without the effect of contributions)", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "m4ux_f04_drawdowns.png"); plt.close(fig)

    # F5: telltale
    fig, ax = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True)
    for num, den, ls, c, t in ((r20, core, "-", AZ, "÷ GDE/RSST only"), (r20, qqq, "--", VM, "÷ QQQ only"), (r20, spy, ":", "0.2", "÷ SPY only")):
        s = num.unit / den.unit
        ax[0].plot(s, ls, color=c, lw=1.8, label=t); fim(ax[0], s, t, c)
    for num, den, ls, c, t in ((core, qqq, "-", CZ, "GDE/RSST ÷ QQQ"), (full, qqq, "--", VM, "M4UX ÷ QQQ"), (full, core, "-", AZ, "M4UX ÷ GDE/RSST")):
        s = num.unit / den.unit
        ax[1].plot(s, ls, color=c, lw=1.8, label=t); fim(ax[1], s, t, c)
    for a, t in zip(ax, ("Telltale of the core with 20% M4UX (above 1 = ahead; rising = winning)", "Telltale of the parts")):
        a.axhline(1, color="0.3", lw=0.8); a.set_yscale("log"); a.set_title(t, loc="left"); a.legend(frameon=False, ncol=3); a.margins(x=0.12)
    fig.tight_layout(); fig.savefig(FIG / "m4ux_f05_telltale.png"); plt.close(fig)

    # F6: return by year
    Y = pd.DataFrame({k: r.unit.resample("YE").last().pct_change() for k, r in (("GDE/RSST only", core), ("20% M4UX", r20), ("100% M4UX", full))}).dropna()
    Y.index = Y.index.year
    Y.to_csv(OUT / "return_by_year.csv")
    fig, a = plt.subplots(figsize=(13, 4.5))
    w = 0.4
    a.bar(Y.index - w / 2, Y["GDE/RSST only"] * 100, w - 0.04, color=CZ, label="GDE/RSST only")
    a.bar(Y.index + w / 2, Y["20% M4UX"] * 100, w - 0.04, color=AZ, hatch="//", edgecolor="white", label="20% M4UX (hatched)")
    a.axhline(0, color="0.2", lw=0.8); a.legend(frameon=False); a.set_ylabel("return in the year (%)")
    a.set_xticks(Y.index[::2]); a.set_title("Year-by-year return of the unit, after tax", loc="left")
    fig.savefig(FIG / "m4ux_f06_by_year.png"); plt.close(fig)

    # F7: 10-year windows
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.3))
    for f, ls, c, mk in ((0.0, "-", CZ, "o"), (0.2, "-", AZ, "s"), (0.5, "--", VM, "^"), (1.0, ":", "0.2", "D")):
        ax[0].plot(J[f].index, J[f].irr * 100, ls, marker=mk, ms=4, color=c, lw=1.6, label=f"sleeve {lab(f)}")
        ax[1].plot(J[f].index, J[f].drawdown * 100, ls, marker=mk, ms=4, color=c, lw=1.6, label=f"sleeve {lab(f)}")
    ax[0].set_title("IRR of each 10-year window", loc="left"); ax[1].set_title("Worst drawdown within the window", loc="left")
    for a in ax:
        a.set_xlabel("window start year"); a.legend(frameon=False, ncol=2); a.set_ylabel("%")
    fig.tight_layout(); fig.savefig(FIG / "m4ux_f07_windows.png"); plt.close(fig)

    # F8: Monte Carlo, fan of final equity
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.5))
    for a, yrs in zip(ax, (10, 20)):
        d = M.loc[("historical", yrs, 20)]
        a.fill_between(x, d.p5, d.p95, color=AZ, alpha=0.15, lw=0, label="5% to 95% of paths")
        a.fill_between(x, d.p25, d.p75, color=AZ, alpha=0.30, lw=0, label="25% to 75%")
        a.plot(x, d.p50, "-o", color=AZ, lw=2, label="median")
        a.axhline(10_000 + 1_000 * 12 * yrs, color="0.2", ls=":", lw=1.2, label="total contributed")
        a.set_yscale("log"); a.set_xlabel("target M4UX sleeve (%)"); a.set_ylabel("final equity (US$, log)")
        a.set_title(f"Monte Carlo, {yrs} years, historical scenario", loc="left"); a.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(FIG / "m4ux_f08_mc_fan.png"); plt.close(fig)

    # F9: Monte Carlo, chance of beating the pure core and drawdown, by scenario
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.3))
    for name, ls, c, mk in (("historical", "-", AZ, "o"), ("half the edge", "--", VM, "s"), ("no edge", ":", "0.2", "^")):
        d = M.loc[(name, 10, 20)]
        ax[0].plot(x[1:], d.p_wins.iloc[1:] * 100, ls, marker=mk, color=c, lw=1.8, label=name)
        ax[1].plot(x, d.drawdown_med * 100, ls, marker=mk, color=c, lw=1.8, label=name)
    ax[0].axhline(50, color="0.3", lw=0.8); ax[0].set_title("Chance of finishing above the pure core in 10 years", loc="left")
    ax[1].set_title("Median max drawdown in 10 years", loc="left")
    for a in ax:
        a.set_xlabel("target M4UX sleeve (%)"); a.set_ylabel("%"); a.legend(frameon=False)
    fig.tight_layout(); fig.savefig(FIG / "m4ux_f09_mc_scenarios.png"); plt.close(fig)

    # F10: actual sleeve over time
    r20n, r20a = cm.run(P, m4ux.START, f=0.2, contrib_mode="balance", transfer="never"), cm.run(P, m4ux.START, f=0.2, contrib_mode="balance", transfer="annual")
    fig, a = plt.subplots(figsize=(11, 4.3))
    for r, ls, c, t in ((r20n, "--", VM, "no transfer"), (r20a, ":", "0.2", "annual adjustment"), (r20, "-", AZ, "5 p.p. band")):
        s = r.sleeve / r.equity * 100
        a.plot(s, ls, color=c, lw=1.5, label=t); fim(a, s, t, c)
    a.axhline(20, color=CZ, lw=2.5); a.set_ylabel("actual M4UX sleeve (%)"); a.legend(frameon=False, ncol=3); a.margins(x=0.1)
    a.set_title("20% target sleeve: how far the actual sleeve drifts from target under each rule", loc="left")
    fig.savefig(FIG / "m4ux_f10_actual_sleeve.png"); plt.close(fig)
    # F11: M4UX composition over time
    W = P["Wdf"].loc[m4ux.START:].reindex(columns=["TQQQ", "ZROZ", "BIL", "PSQ"]).fillna(0.0) * 100
    est = {"TQQQ": (AZ, None), "ZROZ": (VM, "//"), "BIL": ("0.78", None), "PSQ": ("0.15", "xx")}
    plt.rcParams["hatch.linewidth"] = 1.1
    fig, ax = plt.subplots(2, 1, figsize=(11, 7.6), gridspec_kw={"height_ratios": [1, 1]})
    for a, d, tit, kw in ((ax[0], W.rolling(252).mean().dropna(), "12-month moving average of each asset's weight", {}),
                          (ax[1], W.loc[W.index[-1] - pd.DateOffset(months=24):], "Daily target weight, last 24 months", {"step": "post"})):
        base = np.zeros(len(d))
        for c in d.columns:
            cor, h = est[c]
            a.fill_between(d.index, base, base + d[c].to_numpy(), facecolor=cor, hatch=h, edgecolor="white", linewidth=0.0, label=c, **kw)
            base = base + d[c].to_numpy()
        a.set_ylim(0, 100); a.set_ylabel("% of M4UX"); a.set_title(tit, loc="left"); a.margins(x=0)
    m0 = W.rolling(252).mean().dropna()
    y0 = 0.0
    for c in W.columns:                                      # direct label in the middle of each band, at the end of the period
        v = float(m0[c].iloc[-1])
        if v > 4:
            ax[0].annotate(c, (m0.index[-1], y0 + v / 2), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9)
        y0 += v
    ax[0].legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.08))
    fig.suptitle("M4UX composition: TQQQ (solid), ZROZ (// hatch), BIL (light gray), PSQ (dark, xx)", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "m4ux_f11_composition.png"); plt.close(fig)
    dec = (W.groupby((W.index.year // 10) * 10).mean()).round(1)
    dec.loc["1988–2026"] = W.mean().round(1)
    dec["days with ZROZ in defense (%)"] = list((W["ZROZ"] > 0).groupby((W.index.year // 10) * 10).mean().mul(100).round(0)) + [round(float((W["ZROZ"] > 0).mean() * 100))]
    dec["days 100% out of TQQQ (%)"] = list((W["TQQQ"] <= 0).groupby((W.index.year // 10) * 10).mean().mul(100).round(1)) + [round(float((W["TQQQ"] <= 0).mean() * 100), 1)]
    dec.to_csv(OUT / "composition_m4ux.csv")
    return qqq, spy, Y


# ---------------------------------------------------------------- 4. text
def report(P, runs, T, J, M, edge, qqq, spy, Y, info):
    rf = P["rf"]
    core, r20, full = runs[0.0], runs[0.2], runs[1.0]
    rc, rs = unit_r(core), unit_r(full)
    risk = pf.risk_split(rc, rs, 0.2)
    bq, bs = cm.measures(qqq, rf), cm.measures(spy, rf)
    best_sh, best_dd = T.sharpe.idxmax(), T.drawdown.idxmax()
    L = []
    A = L.append
    A("# 55 GDE / 45 RSST core with an M4UX sleeve\n")
    A(f"Simulation from {m4ux.START[:4]} to Nov/2026: 10,000 initial + 1,000 per month, 15% tax, 5 bps cost, liquidating at the end. "
      "Generated by `scripts/portfolio/portfolio_m4ux_report.py`.\n")
    A("## 1. Summary\n")
    A(f"- **The sleeve improves the portfolio at any size up to about 50%.** From 0% to 20%, the IRR goes from {pc(T.irr[0.0])} to "
      f"{pc(T.irr[0.2])}, the Sharpe from {nm(T.sharpe[0.0])} to {nm(T.sharpe[0.2])} and the max drawdown from {pc(T.drawdown[0.0], 0)} to {pc(T.drawdown[0.2], 0)}.")
    A(f"- **The smallest drawdown is at {lab(best_dd)}** ({pc(T.drawdown[best_dd], 0)}) and **the highest Sharpe at {lab(best_sh)}** ({nm(T.sharpe[best_sh])}). "
      f"Above 50% the drawdown rises again up to the {pc(T.drawdown[1.0], 0)} of pure M4UX.")
    A(f"- **The return grows almost in a straight line with the sleeve**: every 10 p.p. adds about {nm((T.irr[1.0] - T.irr[0.0]) * 10, 1)} p.p. of IRR.")
    A("- **Everything depends on M4UX's historical edge continuing.** In the Monte Carlo with no edge, the sleeve stops beating the pure core (section 7).")
    A("- **Almost all of the history is simulated**: the real GDE and RSST exist since 2022 and 2023 (section 10).\n")
    A("## 2. What is being tested\n")
    A("**Long-term core:** 55% GDE (0.9 × S&P 500 + 0.9 × gold) and 45% RSST (S&P 500 + managed futures). "
      "I never sell one to buy the other; the contribution fixes the proportion.\n")
    A("**M4UX:** unified, leveraged Blend 4, built only with TQQQ (and PSQ on the rare days of negative exposure).\n")
    A("```\nevery day, after the close:\n  run the 4 Blend 4 rules, 25% each\n"
      "  B = 2 × (weight in QQQ + SPY) + 3 × (weight in QLD) − (weight in PSQ)\n  if B ≥ 0:  TQQQ = B / 3\n"
      "  else:      PSQ = −B\n  defense = the rest, in ZROZ if ZROZ > SMA200(ZROZ), else in BIL\n"
      "  order at the next open only if some asset changed by more than 5 p.p.\n```\n")
    A(f"![M4UX composition]({REL}m4ux_f11_composition.png)\n")
    dec = pd.read_csv(OUT / "composition_m4ux.csv", index_col=0)
    A(tab(["Mean weight (%)", "TQQQ", "ZROZ", "BIL", "PSQ", "Days with ZROZ in defense", "Days without TQQQ"],
          [[(str(i) + "s") if str(i).isdigit() else i] + [nm(r[c], 1) for c in ("TQQQ", "ZROZ", "BIL", "PSQ")] +
           [nm(r["days with ZROZ in defense (%)"], 0) + "%", nm(r["days 100% out of TQQQ (%)"], 1) + "%"] for i, r in dec.iterrows()]))
    A("\nTQQQ stays almost always between 33% and 75% of M4UX; the rest is the defense, which alternates between ZROZ and BIL according to ZROZ's 200-day average.\n")
    A("**A step that can be simplified: PSQ.** Net exposure is negative on about 2.5% of days (249 of 9,800 since 1988, "
      "in episodes of about 3 days; 61 of them in 2022). Replacing PSQ with cash on those days, after tax: from 1988 to 2026 the return goes from 32.2% to 32.0% per year, "
      "the Sharpe from 0.833 to 0.828 and the max drawdown stays the same (−60%); from 2011 to 2026, 34.0% to 33.4% and Sharpe from 1.05 to 1.03. "
      "PSQ's gain comes from two down years (+6.3 p.p. in 2002 and +7.0 in 2022); without the best year the balance is negative. "
      "I kept it as cheap bear-market insurance, but the three-asset version (TQQQ, ZROZ, BIL) is a valid choice. "
      "Details in `output/blend4/optimization/unified/README.md`, round 7.\n")
    A("**Core rule** (the one used throughout the report, except section 8):\n")
    A("```\non the contribution day (1st trading day of the month):\n  target = F in M4UX, (1 − F) × 55% in GDE, (1 − F) × 45% in RSST\n"
      "  split the contribution in proportion to what each bucket is missing to reach target\nevery day:\n"
      "  if the M4UX sleeve drifted outside F ± 5 p.p. of the total, transfer to go back to F\n```\n")
    A("## 3. Sleeve from 0% to 100%\n")
    A(f"![Sweep]({REL}m4ux_f01_sweep.png)\n")
    A(tab(["Sleeve", "Final equity", "IRR", "Sharpe", "Max drawdown", "Worst year", "Actual sleeve (min–max)", "Sales/year", "Bootstrap × 0%"],
          [[lab(f), usd(T.final[f]), pc(T.irr[f]), nm(T.sharpe[f]), pc(T.drawdown[f], 0), pc(T.worst_year[f], 0),
            "" if f in (0, 1) else f"{pc(T.sleeve_min[f], 0)}–{pc(T.sleeve_max[f], 0)}", nm(T.transfers_year[f], 1),
            "" if f == 0 else pc(T.bs_accept[f], 0)] for f in FS]))
    A(f"\nTotal contributed: {usd(T.contributed[0.0])}. Bootstrap: fraction of 2,000 paths in which the portfolio with a sleeve passes the acceptance criterion "
      "against the pure core (an improvement of 0.02 Sharpe or 1 p.p. of drawdown without worsening the other); the cutoff is 70%.\n")
    A(f"![Risk and return]({REL}m4ux_f02_risk_return.png)\n")
    A("The same test starting in 2000 (without the reconstructed RSST stretch) and in 2011 (real ETFs in M4UX):\n")
    A(tab(["Sleeve", "IRR 2000–26", "Sharpe", "Drawdown", "IRR 2011–26", "Sharpe", "Drawdown"],
          [[lab(f), pc(T["2000_irr"][f]), nm(T["2000_sharpe"][f]), pc(T["2000_drawdown"][f], 0), pc(T["2011_irr"][f]), nm(T["2011_sharpe"][f]),
            pc(T["2011_drawdown"][f], 0)] for f in FS]))
    A("\n## 4. Curves and drawdowns\n")
    A(f"![Equity]({REL}m4ux_f03_equity.png)\n")
    A(tab(["", "Final equity", "IRR", "Sharpe", "Max drawdown", "Worst year"],
          [[n, usd(x["final"]), pc(x["irr"]), nm(x["sharpe"]), pc(x["drawdown"], 0), pc(x["worst_year"], 0)] for n, x in
           (("GDE/RSST only", T.loc[0.0]), ("20% M4UX", T.loc[0.2]), ("100% M4UX", T.loc[1.0]), ("QQQ only", bq), ("SPY only", bs))]))
    A(f"\n![Drawdowns]({REL}m4ux_f04_drawdowns.png)\n")
    A("Result of the unit in each stock-market decline (S&P 500 peak to trough):\n")
    A(tab(["Sleeve"] + list(CRISES), [[lab(f)] + [pc(T[f"q_{c}"][f], 0) for c in CRISES] for f in (0.0, 0.1, 0.2, 0.3, 0.5, 1.0)]))
    A(f"\n![By year]({REL}m4ux_f06_by_year.png)\n")
    A(f"The portfolio with 20% beat the pure core in {int((Y['20% M4UX'] > Y['GDE/RSST only']).sum())} of {len(Y)} years. "
      f"Negative years: {int((Y['GDE/RSST only'] < 0).sum())} in the pure core and {int((Y['20% M4UX'] < 0).sum())} with 20%.\n")
    A("## 5. Telltale\n")
    A("Ratio between the unit of one portfolio and another's. Above 1, the first is ahead; the slope shows who wins over that stretch.\n")
    A(f"![Telltale]({REL}m4ux_f05_telltale.png)\n")
    t1, t2 = r20.unit / core.unit, r20.unit / qqq.unit
    d1 = t1 / t1.cummax() - 1
    A(f"- Against the pure core, the ratio ends at {nm(t1.iloc[-1])} and its worst pullback was {pc(d1.min(), 0)} "
      f"(bottom in {d1.idxmin().date():%m/%Y}).")
    A(f"- Against QQQ, it ends at {nm(t2.iloc[-1])}; the lowest point was {nm(t2.min())} in {t2.idxmin().date():%m/%Y}, at the height of the tech bubble.\n")
    A("## 6. Rolling 10-year windows\n")
    A("29 windows, starting in January from 1988 to 2016. Here the 1,000 contribution really matters.\n")
    A(f"![Windows]({REL}m4ux_f07_windows.png)\n")
    A(tab(["Sleeve", "Median IRR", "Worst IRR", "Median drawdown", "Worst drawdown", "Median final", "Worst final", "Windows that beat 0%"],
          [[lab(f), pc(T.j10_irr_med[f]), pc(T.j10_irr_worst[f]), pc(T.j10_drawdown_med[f], 0), pc(T.j10_drawdown_worst[f], 0), usd(T.j10_final_med[f]),
            usd(T.j10_final_worst[f]), "" if f == 0 else pc(T.j10_wins[f], 0)] for f in FS]))
    A("\nTotal contributed over 10 years: 129k.\n")
    A("## 7. Monte Carlo\n")
    A("3,000 paths per scenario. The daily returns of the core and of M4UX are resampled together, in blocks of 20 days on average, "
      "which preserves the correlation between the two, including in drawdowns. Each path redoes the monthly contribution and the band.\n")
    A(f"Scenarios: **historical**; **half the edge** (takes from M4UX half of what it returned above the core, "
      f"{pc(edge * 252 / 2)} per year); **no edge** (takes all of it, {pc(edge * 252)} per year: M4UX returns the same as the core, with its risk).\n")
    A(f"![Fan]({REL}m4ux_f08_mc_fan.png)\n")
    for yrs in (10, 20):
        d = M.loc[("historical", yrs, 20)]
        A(f"**{yrs} years, historical scenario** (contributed: {usd(10_000 + 12_000 * yrs)}):\n")
        A(tab(["Sleeve", "Final 5%", "Median final", "Final 95%", "Median drawdown", "Drawdown 5% worst", "Chance of drawdown > 40%", "Chance of beating 0%"],
              [[lab(f), usd(d.p5[f]), usd(d.p50[f]), usd(d.p95[f]), pc(d.drawdown_med[f], 0), pc(d.drawdown_p5[f], 0), pc(d.p_dd40[f], 0),
                "" if f == 0 else pc(d.p_wins[f], 0)] for f in FS]))
        A("")
    A(f"![Scenarios]({REL}m4ux_f09_mc_scenarios.png)\n")
    A("Chance of finishing above the pure core, by scenario:\n")
    rows = []
    for f in (0.1, 0.2, 0.3, 0.5, 1.0):
        rows.append([lab(f)] + [pc(M.loc[(c, y, 20)].p_wins[f], 0) for c in ("historical", "half the edge", "no edge") for y in (10, 20)])
    A(tab(["Sleeve", "Historical 10y", "20y", "Half 10y", "20y", "No edge 10y", "20y"], rows))
    d20, d120 = M.loc[("historical", 10, 20)], M.loc[("historical", 10, 120)]
    A(f"\nWith 120-day blocks (crises stay whole), 20% sleeve over 10 years: median final of {usd(d120.p50[0.2])} "
      f"(20-day blocks: {usd(d20.p50[0.2])}), median drawdown of {pc(d120.drawdown_med[0.2], 0)} ({pc(d20.drawdown_med[0.2], 0)}) "
      f"and {pc(d120.p_wins[0.2], 0)} chance of beating the pure core ({pc(d20.p_wins[0.2], 0)}).\n")
    A("## 8. Contribution and transfer rules\n")
    A(f"![Actual sleeve]({REL}m4ux_f10_actual_sleeve.png)\n")
    Pp = pd.read_csv(OUT / "pairs.csv")
    Rr = pd.read_csv(OUT / "rules.csv", index_col=0)
    rows = []
    for k in ("20% | contribution fixed | transfer never", "20% | contribution balance | transfer never"):
        x = Rr.loc[k]
        rows.append([k.split("| ", 1)[1].replace("transfer never", "no transfer").replace(" | ", " + "), usd(x["final"]), pc(x.irr),
                     nm(x.sharpe, 3), pc(x.drawdown, 0), f"{pc(x.sleeve_min, 0)}–{pc(x.sleeve_max, 0)}", nm(x.transfers_year, 1), ""])
    for _, x in Pp[Pp.sleeve == 0.2].iterrows():
        rows.append([x.rule.replace("BASE: ", ""), usd(x["final"]), pc(x.irr), nm(x.sharpe, 3), pc(x.drawdown, 0),
                     f"{pc(x.sleeve_min, 0)}–{pc(x.sleeve_max, 0)}", nm(x.transfers_year, 1), "base" if "BASE" in x.rule else pc(x.bs_accept, 0)])
    A(tab(["Rule (20% target sleeve)", "Final", "IRR", "Sharpe", "Drawdown", "Actual sleeve", "Sales/year", "Bootstrap × base"], rows))
    A("\n- **Without transfers, the sleeve takes over**: M4UX returns double the core and the contribution does not hold it back.")
    A("- **A fixed contribution or a balancing contribution give the same result.**")
    A("- **A 5 p.p. band and an annual adjustment tie**; no bootstrap reaches 70%.")
    A("- **Selling GDE or RSST to fix the 55/45 only increases tax.**\n")
    A("## 9. Risk\n")
    A(tab(["Measure (daily returns, 1988–2026)", "Value"],
          [["Correlation between the core and M4UX", nm(risk["corr"])], ["Correlation on the days the core falls", nm(risk["corr_down"])],
           ["Correlation on the core's worst 5% of days", nm(risk["corr_worst5"])], ["Beta of M4UX relative to the core", nm(risk["beta"])],
           ["Share of total risk that comes from the 20% sleeve", pc(risk["risk_share"], 0)], ["Annual volatility with 20%", pc(risk["vol"])],
           ["Annual volatility of the pure core", pc(rc.std() * np.sqrt(252))], ["Annual volatility of M4UX", pc(rs.std() * np.sqrt(252))]],
          ["---", "---:"]))
    A(f"\nThe 20% sleeve accounts for {pc(risk['risk_share'], 0)} of the risk. The max drawdown falls anyway because the worst drawdowns of the two "
      "sides do not coincide: the pure core has its bottom in 2008–09, and M4UX in 2000–02.\n")
    A("## 10. Data and limits\n")
    A("- **GDE:** GDESIM series from testfol.io (since 1968). Real ETF since 2022.")
    A(f"- **RSST v2:** RSSTSIM from 2000 onwards; before that, SPYSIM + KMLMSIM − CASHX, with a calibrated rate of {pc(info['calibrated rate p.a.'], 2)} per year. "
      f"Over the common stretch, the daily correlation with RSSTSIM is {nm(info['daily correlation'])} and the tracking error {pc(info['tracking error p.a.'])} per year. "
      "Real ETF since 2023.")
    A("- **M4UX:** real ETFs since 2011; before that, reconstructed (leveraged by the study's model, ZROZ and KMLM from testfol.io).")
    A("- **Execution:** before 2011 there is no opening price for the simulated series, so the order executes at the signal's close (optimistic).")
    A("- **KMLMSIM before Dec/2020 is a simulated index**; RSST v2 inherits this uncertainty before 2000.")
    A("- **Monte Carlo:** uses returns already net of each side's tax and charges no extra tax on the transfer between sides. "
      "Resampling the past does not create crises that never happened.")
    A("- **Selection:** M4UX came out of about 300 tested configurations. Part of the historical edge is sample luck; the "
      "\"half\" and \"no edge\" scenarios exist for that.")
    A("- **Fixed dollar contribution:** not adjusted for inflation; after 15 to 20 years it weighs little.\n")
    A("## Files\n")
    A("`sweep_sleeve.csv`, `sweep_windows_10y.csv`, `monte_carlo.csv`, `return_by_year.csv`, `rules.csv`, `pairs.csv`, "
      "`sleeve_by_period.csv`, all in `output/portfolio/m4ux/`, and the figures `m4ux_f01` to `m4ux_f11` in `reports/figures/`.")
    (OUT / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    P, info = cm.load_data()
    runs, T, J = sweep(P)
    M, edge = run_mc(runs)
    qqq, spy, Y = figures(P, runs, T, J, M)
    report(P, runs, T, J, M, edge, qqq, spy, Y, info)
    pd.set_option("display.width", 300, "display.max_columns", 40)
    print(T[["final", "irr", "sharpe", "drawdown", "worst_year", "sleeve_min", "sleeve_max", "bs_accept", "j10_irr_med", "j10_irr_worst",
             "j10_drawdown_worst", "2000_irr", "2000_drawdown", "2011_irr", "2011_drawdown"]].round(3).to_string())
    print(M.loc[("historical", 10, 20)].round(3).to_string())
    print(M.xs(0.2, level="f").round(3).to_string())


if __name__ == "__main__":
    main()
