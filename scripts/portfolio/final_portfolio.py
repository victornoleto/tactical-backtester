"""Final portfolio decision: 70% core (55 GDE / 45 RSST) + 30% M4UX sleeve, with an optional bond bucket. No taxes.

    uv run python -m scripts.portfolio.final_portfolio data     # simulations (about 4 min) -> output/portfolio/final/cache.pkl + CSVs
    uv run python -m scripts.portfolio.final_portfolio figs     # reports/figures/final_<NN>_<name>.png
    uv run python -m scripts.portfolio.final_portfolio report   # reports/06-final-portfolio.md

A = GDE/RSST (55/45), B = M4UX, C = bonds. One rule: contributions go to the bucket furthest below target; M4UX goes
back to target if it drifts 5 p.p. from the total; the A+C side is rebalanced if a bucket drifts 5 p.p. from target.
No taxes.
"""
from __future__ import annotations

import re
import sys
import warnings
from functools import lru_cache
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scripts.portfolio import portfolio_m4ux as cm
from scripts.portfolio import portfolio_m4ux_report as rel
from scripts.blend4 import m4ux
from scripts.blend4 import m4ux_variants as mv
from scripts.blend4 import optimize_blend4 as m
from scripts.blend4 import optimize_blend4_long as lg
from scripts.blend4 import optimize_blend4_unified as u

warnings.filterwarnings("ignore")
OUT = Path("output/portfolio/final")
FIG = Path("reports/figures")
FS = rel.FS
AZ, VM, CZ, PT = rel.AZ, rel.VM, rel.CZ, "0.2"
BOND = "IEF"
CR = {"1990": "1990", "1998": "1998", "2000–02": "2000-02", "2007–09": "2007-09", "2018": "2018", "Covid 2020": "2020", "2022": "2022",
      "2025": "2025"}
SC = {"historical": "historical edge", "half the edge": "half the edge", "no edge": "no edge"}


BEAR22 = ("2021-11-19", "2022-12-28")


@lru_cache(maxsize=None)
def _mv():
    return mv.prep()


def _swap(W, a, b):                                     # defense always in `b` (M4UX-2: ZROZ -> BIL; TQQQ + fixed ZROZ: BIL -> ZROZ)
    W = W.copy()
    W[b] = W.get(b, 0.0) + W.pop(a)
    return W


VARIANTS = {"M4": lambda d: m.ref_w(d, "u"), "M4X": lambda d: m.ref_w(d, "l"), "M4UX": m4ux.weights,
            "M4UX-3": lambda d: mv.weights(d, up="tqqq", no_inv=True),
            "M4UX-2": lambda d: _swap(mv.weights(d, up="tqqq", no_inv=True), "ZROZ", "BIL"),
            "TQQQ + fixed ZROZ": lambda d: _swap(mv.weights(d, up="tqqq", no_inv=True), "BIL", "ZROZ")}


@lru_cache(maxsize=None)
def variants() -> pd.DataFrame:
    """M4 -> M4UX and the simplifications, pre-tax: 1988-2026 (long series) and 2011-2026 (real ETFs)."""
    ds, dl = _mv()
    rows = {}
    for k, f in VARIANTS.items():
        a, b = m._st(f(dl), dl, m4ux.START, None, tax_rate=0.0), m._st(f(ds), ds, m.START, None, tax_rate=0.0)
        e = b["_gross"].loc[BEAR22[0]:BEAR22[1]]
        y = b["_gross"].resample("YE").last().pct_change().dropna()
        rows[k] = {"cagr": a["cagr"], "sharpe": a["sh"], "dd": a["dd"], "cagr11": b["cagr"], "sharpe11": b["sh"], "dd11": b["dd"],
                   "worst_year11": y.min(), "bear22": e.iloc[-1] / e.iloc[0] - 1, "trades": b["turns"]}
    T = pd.DataFrame(rows).T
    T.to_csv(OUT / "m4ux_variants.csv")
    return T


def m4ux_w() -> pd.DataFrame:
    """M4UX daily target weight since 1988, in %."""
    return m4ux.weights(_mv()[1]).loc[m4ux.START:].reindex(columns=["TQQQ", "ZROZ", "BIL", "PSQ"]).fillna(0.0) * 100


RULE_NAMES = {"r1": "R1 Simple S&P 500", "r2": "R2 Pop Bot", "r3": "R3 Beat The Market V2", "r4": "R4 QLD FTLT"}
PERIODS = {"Full (1988–2026)": None, "Last 30 years": 30, "Last 20 years": 20, "Last 10 years": 10}


def sleeve_w(dt, k: str) -> pd.DataFrame:
    """One rule alone, built as in M4UX: QQQ/SPY -> 2/3 TQQQ + 1/3 defense, QLD -> TQQQ, PSQ -> PSQ,
    SHY/BIL -> defense (ZROZ if above its SMA200, else BIL). The four at 25% each are M4UX without netting the PSQ."""
    W = dt.RW[k]
    g = lambda c: W[c] if c in W else 0.0               # noqa: E731
    out = pd.DataFrame({"TQQQ": 2 / 3 * (g("QQQ") + g("SPY")) + g("QLD"), "PSQ": g("PSQ"),
                        "BIL": 1 / 3 * (g("QQQ") + g("SPY")) + g("SHY") + g("BIL")}).fillna(0.0)
    out = out.loc[:, (out != 0).any()]
    return u.with_def(out, u.s_trend(dt, "ZROZ", m4ux.SMA))


@lru_cache(maxsize=None)
def sleeves() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Daily curves (pre-tax, 5 bps) of the 4 rules and of M4UX since 1988, the table by period and the correlations."""
    _, dl = _mv()
    cur = {RULE_NAMES[k]: m._st(sleeve_w(dl, k), dl, m4ux.START, None, tax_rate=0.0)["_gross"] for k in m.M4}
    cur["M4UX (all four, netted)"] = m._st(m4ux.weights(dl), dl, m4ux.START, None, tax_rate=0.0)["_gross"]
    E = pd.DataFrame(cur).dropna()
    rf = dl.rf.reindex(E.index).fillna(0.0)
    rows = []
    for lab, yrs in PERIODS.items():
        e = E if yrs is None else E.loc[E.index[-1] - pd.DateOffset(years=yrs):]
        r = e.pct_change().dropna()
        for c in E:
            x = r[c]
            ex = x - rf.loc[x.index]
            rows.append({"period": lab, "strategy": c, "cagr": (e[c].iloc[-1] / e[c].iloc[0]) ** (252 / len(x)) - 1,
                         "sharpe": ex.mean() / x.std() * 252 ** .5, "dd": (e[c] / e[c].cummax() - 1).min(), "vol": x.std() * 252 ** .5})
    T = pd.DataFrame(rows)
    r = E.pct_change().dropna()
    T.to_csv(OUT / "sleeves.csv", index=False)
    return E, T, r[list(RULE_NAMES.values())].corr()


def subset_w(dt, rules) -> pd.DataFrame:
    """M4UX built from only some of the rules, equal weight (same netting and same defense)."""
    W = m.mix(dt, {k: 1 / len(rules) for k in rules})
    g = lambda c: W[c] if c in W else 0.0               # noqa: E731
    B = 2 * g("QQQ") + 2 * g("SPY") + 3 * g("QLD") - g("PSQ")
    out = pd.DataFrame({"TQQQ": np.clip(B, 0, None) / 3, "PSQ": np.clip(-B, 0, None)}, index=W.index)
    out["BIL"] = 1 - out.sum(axis=1)
    return u.with_def(out, u.s_trend(dt, "ZROZ", m4ux.SMA))


@lru_cache(maxsize=None)
def drop_rule() -> pd.DataFrame:
    """M4UX with all 4 rules x without R2 x without R4. Pre-tax, 5 bps; paired bootstrap against M4UX (2011-2026)."""
    ds, dl = _mv()
    sets = {"M4UX (all four)": m.M4, "Without R2 (R1/R3/R4)": ("r1", "r3", "r4"), "Without R4 (R1/R2/R3)": ("r1", "r2", "r3")}
    rows, ref = {}, None
    for n, rs in sets.items():
        a, b = m._st(subset_w(dl, rs), dl, m4ux.START, None, tax_rate=0.0), m._st(subset_w(ds, rs), ds, m.START, None, tax_rate=0.0)
        e, q = a["_gross"], a["_gross"].loc[a["_gross"].index[-1] - pd.DateOffset(years=10):]
        x = {"cagr": a["cagr"], "sharpe": a["sh"], "dd": a["dd"], "dd10": (q / q.cummax() - 1).min(), "cagr11": b["cagr"], "sharpe11": b["sh"]}
        for c, cur, (lo, hi) in (("q2000", e, ("2000-03-24", "2002-10-09")), ("q2022", b["_gross"], BEAR22)):   # 2022 on the real ETFs, as in the variants table
            z = cur.loc[lo:hi]
            x[c] = z.iloc[-1] / z.iloc[0] - 1
        r = b["_gross"].pct_change().iloc[1:]
        if ref is None:
            ref = r
        else:
            x["bs_sharpe"] = m.bootstrap(r, ref, ds.rf)["bs_p_sh"]
        rows[n] = x
    T = pd.DataFrame(rows).T
    T.to_csv(OUT / "drop_rule.csv")
    return T


def R(P, a, b, c, bond=BOND, start=m4ux.START, end=None, **kw):
    return cm.run(P, start, end, tax=0.0, **{**cm.abc(a, b, c, bond, core_sell=0.05), **kw})


def bh0(P, t, start=m4ux.START):
    dl = P["dl"]
    Q = {**P, "W": np.ones((len(P["idx"]), 1)), "O": dl.O[[t]].to_numpy(float), "C": dl.C[[t]].to_numpy(float)}
    return cm.run(Q, start, f=1.0, tax=0.0)


def ur(r):
    return r.unit.pct_change().dropna()


def row_stats(P, r):
    x = cm.measures(r, P["rf"])
    for c, (a, z) in rel.CRISES.items():
        s = r.unit.loc[a:z]
        x[f"q_{c}"] = s.iloc[-1] / s.iloc[0] - 1 if len(s) > 1 else np.nan
    return x


def sweep(P, combos: dict) -> tuple[pd.DataFrame, dict, dict]:
    rf = P["rf"]
    runs = {k: R(P, *v) for k, v in combos.items()}
    T = pd.DataFrame({k: row_stats(P, r) for k, r in runs.items()}).T
    J = {}
    for k, v in combos.items():
        for ini in ("2000-01-03", "2011-02-23"):
            x = cm.measures(R(P, *v, start=ini), rf)
            T.loc[k, [f"{ini[:4]}_irr", f"{ini[:4]}_sharpe", f"{ini[:4]}_drawdown"]] = [x["irr"], x["sharpe"], x["drawdown"]]
        d = pd.DataFrame([cm.measures(R(P, *v, start=f"{y}-01-01", end=f"{y + 9}-12-31"), rf) for y in range(1988, 2017)],
                         index=range(1988, 2017))
        J[k] = d
        T.loc[k, ["j10_irr_med", "j10_irr_worst", "j10_drawdown_med", "j10_drawdown_worst", "j10_final_med", "j10_final_worst"]] = [
            d.irr.median(), d.irr.min(), d.drawdown.median(), d.drawdown.min(), d["final"].median(), d["final"].min()]
    k0 = list(combos)[0]
    for k in combos:
        T.loc[k, "j10_wins"] = float((J[k].irr > J[k0].irr).mean())
        if k != k0:
            b = m.bootstrap(ur(runs[k]), ur(runs[k0]), rf)
            T.loc[k, ["bs_sharpe", "bs_drawdown"]] = [b["bs_p_sh"], b["bs_p_dd"]]
    return T, J, runs


def data():
    OUT.mkdir(parents=True, exist_ok=True)
    P, info = cm.load_data()
    rf, dl = P["rf"], P["dl"]
    D = {"info": info}
    # 1. A x B
    TB, JB, RB = sweep(P, {f: (1 - f, f, 0.0) for f in FS})
    TB.to_csv(OUT / "sweep_B.csv")
    # 2. bond choice (B = 30%)
    rows = []
    for ini in ("1988-01-04", "2000-01-03"):
        base = row_stats(P, R(P, .7, .3, 0, start=ini))
        for bond in cm.BONDS:
            for c in (.1, .2, .3, .4):
                x = row_stats(P, R(P, .7 - c, .3, c, bond, start=ini))
                rows.append({"start": ini[:4], "bond": bond, "C": c, **{k: x[k] for k in ("irr", "sharpe", "drawdown", "worst_year", "q_2022")},
                             "d_irr": x["irr"] - base["irr"], "d_drawdown": x["drawdown"] - base["drawdown"],
                             "ratio": (x["drawdown"] - base["drawdown"]) / max(1e-9, base["irr"] - x["irr"])})
    BC = pd.DataFrame(rows)
    BC.to_csv(OUT / "bond_choice.csv", index=False)
    # 3. C from 0 to 100% with A:B = 70:30
    TC, JC, RC = sweep(P, {c: (.7 * (1 - c), .3 * (1 - c), c) for c in FS})
    TC.to_csv(OUT / "sweep_C.csv")
    # 4. Monte Carlo
    rc, rs = ur(RB[0.0]), ur(RB[1.0])
    edge = float((rs - rc).mean())
    mc = {}
    for name, sh in (("historical", 0.0), ("half the edge", edge / 2), ("no edge", edge)):
        for yrs in (10, 20):
            mc[(name, yrs, 20)] = rel.summarize_mc(rel.monte_carlo(rc, rs, years=yrs, block=20, shift=sh))
    for yrs in (10, 20):
        mc[("historical", yrs, 120)] = rel.summarize_mc(rel.monte_carlo(rc, rs, years=yrs, block=120, seed=1))
    MC = pd.concat(mc, names=["scenario", "years", "block"])
    MC.to_csv(OUT / "monte_carlo.csv")
    # portfolio with bonds in the Monte Carlo: A+C side as the "core" and 30% M4UX
    rcb = ur(R(P, 5 / 7, 0.0, 2 / 7))
    old, rel.FS = rel.FS, [0.0, 0.3]
    rows = []
    for name, sh in (("historical", 0.0), ("half the edge", edge / 2), ("no edge", edge)):
        a = rel.monte_carlo(rc, rs, years=10, block=20, shift=sh)
        b = rel.monte_carlo(rcb, rs, years=10, block=20, shift=sh)
        pure, p73, p532 = a[a.f == 0.0], a[a.f == 0.3], b[b.f == 0.3]
        for lab, d in (("100/0/0", pure), ("70/30/0", p73), ("50/30/20", p532)):
            rows.append({"scenario": name, "portfolio": lab, "p5": d.final.quantile(.05), "p50": d.final.median(), "p95": d.final.quantile(.95),
                         "dd_med": d.drawdown.median(), "dd_p5": d.drawdown.quantile(.05), "p_dd40": float((d.drawdown < -0.40).mean()),
                         "p_beats": float((d.final.to_numpy() > pure.final.to_numpy()).mean())})
    rel.FS = old
    MCB = pd.DataFrame(rows)
    MCB.to_csv(OUT / "monte_carlo_bonds.csv", index=False)
    # 5. references and M4UX steps
    BH = {t: bh0(P, t) for t in ("QQQ", "SPY", "QLD", "TQQQ")}
    ds, _ = lg.prep()
    steps = {}
    for name, f in (("M4 (4 rules, unlevered)", lambda dt: m.ref_w(dt, "u")), ("M4X (one leverage step up)", lambda dt: m.ref_w(dt, "l")),
                    ("Netted (QLD/TQQQ/PSQ + BIL)", lambda dt: m4ux.weights(dt, "", tqqq_only=False)),
                    ("Netted + ZROZ/BIL defense", lambda dt: m4ux.weights(dt, tqqq_only=False)), ("M4UX (TQQQ only)", m4ux.weights)):
        a, b = m._st(f(dl), dl, m4ux.START, None, tax_rate=0.0), m._st(f(ds), ds, m.START, None, tax_rate=0.0)
        steps[name] = {"cagr": a["cagr"], "sharpe": a["sh"], "dd": a["dd"], "cagr11": b["cagr"], "sharpe11": b["sh"], "dd11": b["dd"],
                       "trades": b["turns"]}
    ST = pd.DataFrame(steps).T
    ST.to_csv(OUT / "m4ux_steps.csv")
    W = P["Wdf"].loc[m4ux.START:]
    D.update(TB=TB, JB=JB, BC=BC, TC=TC, MC=MC, MCB=MCB, edge=edge, ST=ST, wmean=W.mean().to_dict(),
             curves={**{f"B{int(f * 100)}": (RB[f].equity, RB[f].unit, RB[f].sleeve) for f in (0.0, 0.3, 1.0)},
                     **{t: (r.equity, r.unit, None) for t, r in BH.items()},
                     **{f"C{int(c * 100)}": (RC[c].equity, RC[c].unit, None) for c in (0.2, 0.4)}},
             bh={t: cm.measures(r, rf) for t, r in BH.items()},
             drift={k: (lambda r: r.sleeve / r.equity)(R(P, .7, .3, 0, **kw)) for k, kw in
                    (("no transfers", dict(transfer="never", core_sell=None)), ("±5 pp band", {}))})
    rc30 = ur(RB[0.3])
    D["risk"] = {"corr": float(rc.corr(rs)), "corr_down": float(rc[rc < 0].corr(rs[rc < 0])), "vol_core": float(rc.std() * 252 ** .5),
                 "vol_m4ux": float(rs.std() * 252 ** .5), "vol_30": float(rc30.std() * 252 ** .5)}
    pd.to_pickle(D, OUT / "cache.pkl")
    pd.set_option("display.width", 300, "display.max_columns", 40)
    print(TB[["final", "irr", "sharpe", "drawdown", "worst_year", "transfers_year", "j10_irr_med", "j10_irr_worst", "j10_drawdown_worst", "2000_irr", "2000_drawdown"]].round(3))
    print(TC[["final", "irr", "sharpe", "drawdown", "worst_year", "j10_irr_worst", "j10_drawdown_worst", "q_2022", "q_2007–09", "q_2000–02"]].round(3))
    print(BC.round(3).to_string(index=False)); print(MCB.round(3).to_string(index=False)); print(ST.round(3)); print(D["risk"], D["bh"])


# ---------------------------------------------------------------- figures
def end(ax, s, txt, dy=0):
    ax.annotate(txt, (s.index[-1], s.iloc[-1]), xytext=(6, dy), textcoords="offset points", va="center", fontsize=9, color="0.15")


def figs():
    FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25,
                         "figure.dpi": 130, "savefig.bbox": "tight", "axes.titleweight": "bold"})
    D = pd.read_pickle(OUT / "cache.pkl")
    TB, TC, JB, MC, BC, ST, CU = D["TB"], D["TC"], D["JB"], D["MC"], D["BC"], D["ST"], D["curves"]
    x = [f * 100 for f in FS]

    # 01 return stacking
    fig, a = plt.subplots(figsize=(9, 3.6))
    rows = [("Plain S&P 500 fund", 100, 0, 0), ("GDE", 90, 90, 0), ("RSST", 100, 0, 100), ("55% GDE + 45% RSST", 94.5, 49.5, 45)]
    for i, (n, eq, g, mf) in enumerate(rows[::-1]):
        a.barh(i, eq, color=CZ, edgecolor="white", label="US large-cap stocks" if i == 0 else None)
        a.barh(i, g, left=eq, color=VM, hatch="//", edgecolor="white", label="Gold (hatched)" if i == 0 else None)
        a.barh(i, mf, left=eq + g, color=AZ, hatch="..", edgecolor="white", label="Managed futures (dotted)" if i == 0 else None)
        for v, l0 in ((eq, 0), (g, eq), (mf, eq + g)):
            if v:
                a.text(l0 + v / 2, i, f"{v:g}%", ha="center", va="center", fontsize=9, color="white" if l0 == 0 else "0.1",
                       bbox=None if l0 == 0 else dict(fc="white", ec="none", pad=1))
        a.text(eq + g + mf + 3, i, f"= {eq + g + mf:g}% exposure", va="center", fontsize=9)
    a.set_yticks(range(4)); a.set_yticklabels([r[0] for r in rows[::-1]]); a.set_xlim(0, 245); a.grid(False)
    a.axvline(100, color="0.2", lw=1, ls=":"); a.set_xlabel(r"exposure per \$100 invested")
    a.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.22))
    a.set_title(r"Return stacking: more than \$100 of exposure per \$100", loc="left")
    fig.savefig(FIG / "final_01_return_stacking.png"); plt.close(fig)

    # 02 M4UX flow
    fig, a = plt.subplots(figsize=(11, 4.6)); a.axis("off"); a.set_xlim(0, 11); a.set_ylim(0, 4.6)
    def box(x0, y0, w, h, t, **k):
        a.add_patch(plt.Rectangle((x0, y0), w, h, fc=k.get("fc", "white"), ec="0.2", lw=k.get("lw", 1.2), ls=k.get("ls", "-")))
        a.text(x0 + w / 2, y0 + h / 2, t, ha="center", va="center", fontsize=k.get("fs", 9))
    for i, t in enumerate(("Simple S&P 500\n(trend + dip)", "Pop Bot\n(stocks vs bonds RSI)", "Beat The Market V2\n(trend, de-risk if hot)", "QLD FTLT\n(trend + overbought hedge)")):
        box(0.1, 3.55 - i * 1.1, 2.5, 0.85, t)
        a.annotate("", (3.4, 2.3), (2.6, 3.97 - i * 1.1), arrowprops=dict(arrowstyle="->", color="0.3"))
    box(3.4, 1.55, 2.6, 1.5, "25% each, one step\nmore leverage,\nthen NET into one\nNasdaq exposure B", lw=2)
    a.annotate("", (6.8, 2.3), (6.0, 2.3), arrowprops=dict(arrowstyle="->", color="0.3"))
    box(6.8, 2.5, 3.9, 1.2, "B ≥ 0:  TQQQ = B / 3", lw=2)
    box(6.8, 0.9, 3.9, 1.2, "B < 0 (rare):  PSQ = −B", lw=2)
    box(3.4, 0.1, 7.3, 0.5, "whatever is left → ZROZ if ZROZ > its 200-day average, else BIL", ls="--")
    a.set_title("M4UX in one picture (signals at the close, orders at the next open, trade only if a weight moved > 5 pp)", loc="left", fontsize=10)
    fig.savefig(FIG / "final_02_m4ux_flow.png"); plt.close(fig)

    # 03 steps and simplifications
    V = variants().loc[["M4", "M4X", "M4UX", "M4UX-3", "M4UX-2"]]
    names = [n + ("\n(I run this)" if n == "M4UX" else "") for n in V.index]
    plt.rcParams["hatch.linewidth"] = 1.1
    fig, ax = plt.subplots(1, 4, figsize=(14, 3.8))
    for a, col, tit, k in ((ax[0], "cagr", "CAGR, 1988–2026", 100), (ax[1], "sharpe", "Sharpe, 1988–2026", 1), (ax[2], "dd", "Max drawdown, 1988–2026", 100),
                           (ax[3], "bear22", "2022 bear market (Nov 2021–Dec 2022)", 100)):
        v = V[col] * k
        bars = a.bar(names, v, color=CZ, edgecolor="0.2", width=0.6)
        bars[2].set_hatch("//"); bars[2].set_facecolor(AZ); bars[2].set_linewidth(2)
        for i, y in enumerate(v):
            a.text(i, y, f"{y:+.0f}%" if col == "bear22" else f"{y:.1f}%" if k == 100 else f"{y:.2f}", ha="center",
                   va="bottom" if y >= 0 else "top", fontsize=9)
        a.axhline(0, color="0.3", lw=0.8); a.set_title(tit, loc="left", fontsize=10); a.tick_params(axis="x", labelsize=8)
    fig.suptitle("M4 → M4X → M4UX, and two simpler versions (no taxes; hatched bar with thick border = the version I run)", x=0.01, ha="left", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "final_03_m4ux_steps.png"); plt.close(fig)

    # 04 M4UX composition
    W = m4ux_w()
    est = {"TQQQ": (AZ, None), "ZROZ": (VM, "//"), "BIL": ("0.82", None), "PSQ": ("0.15", "xx")}
    fig, ax = plt.subplots(2, 1, figsize=(11, 7.6))
    m0 = W.rolling(252).mean().dropna()
    for a, d, tit, kw in ((ax[0], m0, "12-month moving average of each holding's weight, 1988–2026", {}),
                          (ax[1], W.loc[W.index[-1] - pd.DateOffset(months=24):], "Daily target weight, last 24 months", {"step": "post"})):
        base = np.zeros(len(d))
        for c in d.columns:
            cor, h = est[c]
            a.fill_between(d.index, base, base + d[c].to_numpy(), facecolor=cor, hatch=h, edgecolor="white", linewidth=0.0, label=c, **kw)
            base = base + d[c].to_numpy()
        a.set_ylim(0, 100); a.set_ylabel("% of M4UX"); a.set_title(tit, loc="left"); a.margins(x=0); a.grid(False)
    y0 = 0.0
    for c in W.columns:                                      # direct label in the middle of each band, at the end of the period
        v = float(m0[c].iloc[-1])
        if v > 4:
            ax[0].annotate(c, (m0.index[-1], y0 + v / 2), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9)
        y0 += v
    ax[0].legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.08))
    fig.suptitle("What M4UX holds: TQQQ (solid), ZROZ (hatched //), BIL (light), PSQ (dark, xx)", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "final_04_m4ux_composition.png"); plt.close(fig)

    # 05 the four rules as sleeves, over four periods
    E, _, _ = sleeves()
    sty = dict(zip(E.columns, ((CZ, "-", 1.4), (VM, "--", 1.4), (AZ, ":", 1.8), (PT, "-.", 1.4), ("0.0", "-", 2.6))))
    short = {c: c.split(" ")[0] if c.startswith("R") else "M4UX" for c in E.columns}
    fig, ax = plt.subplots(2, 2, figsize=(13, 8.6))
    for a, (lab, yrs) in zip(ax.flat, PERIODS.items()):
        e = E if yrs is None else E.loc[E.index[-1] - pd.DateOffset(years=yrs):]
        e = e / e.iloc[0]
        for c in e:
            cor, ls, lw = sty[c]
            a.plot(e[c], ls, color=cor, lw=lw, label=c)
        lo, hi = np.log10(e.min().min()), np.log10(e.max().max())
        gap, y = (hi - lo) * 0.045, None                    # direct label, pushed down when it touches the one above
        for v, c in sorted(((float(np.log10(e[c].iloc[-1])), c) for c in e), reverse=True):
            y = v if y is None else min(v, y - gap)
            a.annotate(short[c], (e.index[-1], 10 ** y), xytext=(5, 0), textcoords="offset points", va="center", fontsize=8)
        a.set_yscale("log"); a.set_title(f"{lab}: growth of $1", loc="left", fontsize=10); a.margins(x=0.08)
    ax[0, 0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle("M4UX split into its four rules (each one alone, built the same way as M4UX; no taxes, 5 bps). Thick solid = M4UX",
                 x=0.01, ha="left", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "final_05_sleeves.png"); plt.close(fig)

    # M4UX share sweep (panel of 4)
    def panel4(T, xlabel, title, name):
        fig, ax = plt.subplots(1, 4, figsize=(13, 3.6))
        for a, col, tit, k in ((ax[0], "irr", "Money-weighted return (IRR)", 100), (ax[1], "sharpe", "Sharpe", 1), (ax[2], "drawdown", "Max drawdown", 100),
                               (ax[3], "worst_year", "Worst calendar year", 100)):
            a.plot(x, T[col] * k, "-o", color=AZ, lw=2, ms=6, label="1988–2026")
            if col != "worst_year":
                a.plot(x, T[f"2000_{col}"] * k, "--s", color=VM, lw=1.6, ms=5, label="2000–2026")
            a.set_title(tit, loc="left", fontsize=10); a.set_xlabel(xlabel); a.set_xticks(x[::2])
        ax[0].legend(frameon=False)
        fig.suptitle(title, x=0.01, ha="left", fontsize=10)
        fig.tight_layout(); fig.savefig(FIG / f"final_{name}"); plt.close(fig)
    panel4(TB, "M4UX share (%)", "M4UX share from 0% to 100% (circles/solid: since 1988; squares/dashed: since 2000)", "06_sweep_m4ux.png")

    # 07 risk x return
    fig, a = plt.subplots(figsize=(7.5, 5))
    a.plot(-TB.drawdown * 100, TB.irr * 100, "-o", color=AZ, lw=1.5, ms=7, label="GDE/RSST + M4UX (label = M4UX share)")
    for f in FS:
        a.annotate(f"{int(f * 100)}%", (-TB.drawdown[f] * 100, TB.irr[f] * 100), xytext=(6, -3), textcoords="offset points", fontsize=9)
    for t, mk in (("QQQ", "s"), ("TQQQ", "^"), ("QLD", "D"), ("SPY", "v")):
        b = D["bh"][t]
        a.plot(-b["drawdown"] * 100, b["irr"] * 100, mk, color=VM, ms=8)
        a.annotate(f"hold {t}", (-b["drawdown"] * 100, b["irr"] * 100), xytext=(-8, -12 if t == "TQQQ" else 8), textcoords="offset points",
                   fontsize=9, ha="right")
    a.set_xlabel("max drawdown (%)"); a.set_ylabel("IRR (% per year)"); a.legend(frameon=False, loc="center")
    a.set_title("Return vs drawdown, 1988–2026", loc="left")
    fig.savefig(FIG / "final_07_risk_return.png"); plt.close(fig)

    # 08 equity
    fig, a = plt.subplots(figsize=(11, 5.5))
    for k, ls, lw, c, t, dy in (("B0", "-", 3, CZ, "GDE/RSST only", 0), ("B30", "-", 1.8, AZ, "70/30", 0), ("B100", "--", 1.6, VM, "M4UX only", 0),
                                ("QQQ", ":", 1.6, PT, "hold QQQ", -12), ("TQQQ", "-.", 1.3, PT, "hold TQQQ", 12)):
        s = CU[k][0]
        a.plot(s, ls, lw=lw, color=c, label=t); end(a, s, t, dy)
    a.set_yscale("log"); a.legend(frameon=False); a.set_ylabel("portfolio value (US$, log scale)"); a.margins(x=0.1)
    a.set_title(r"\$10,000 start + \$1,000 every month, no taxes", loc="left")
    fig.savefig(FIG / "final_08_equity.png"); plt.close(fig)

    # 10 drawdowns
    fig, ax = plt.subplots(5, 1, figsize=(11, 9), sharex=True, sharey=True)
    for a, (k, t, c) in zip(ax, (("B0", "GDE/RSST only", CZ), ("B30", "70/30", AZ), ("B100", "M4UX only", VM), ("QQQ", "hold QQQ", PT), ("TQQQ", "hold TQQQ", PT))):
        d = CU[k][1] / CU[k][1].cummax() - 1
        a.fill_between(d.index, d * 100, 0, color=c, lw=0)
        a.set_title(f"{t}: worst {d.min() * 100:.0f}%", loc="left", fontsize=10); a.set_ylabel("%")
    fig.suptitle("Drawdown from the previous peak (time-weighted, contributions removed)", x=0.01, ha="left", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "final_10_drawdowns.png"); plt.close(fig)

    # 11 telltale
    fig, ax = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True)
    un = {k: v[1] for k, v in CU.items()}
    for den, ls, c, t, dy in (("B0", "-", AZ, "vs GDE/RSST only", -7), ("QQQ", "--", VM, "vs QQQ", 7), ("SPY", ":", PT, "vs SPY", 0)):
        s = un["B30"] / un[den]
        ax[0].plot(s, ls, color=c, lw=1.8, label=t); end(ax[0], s, t, dy)
    for den, ls, c, t, dy in (("QLD", "-", AZ, "vs QLD (2x)", 7), ("TQQQ", "--", VM, "vs TQQQ (3x)", -7)):
        s = un["B30"] / un[den]
        ax[1].plot(s, ls, color=c, lw=1.8, label=t); end(ax[1], s, t, dy)
    for a, t in zip(ax, ("Telltale: 70/30 divided by each benchmark (above 1 = ahead; rising = winning)", "Same, against the leveraged Nasdaq funds")):
        a.axhline(1, color="0.3", lw=0.8); a.set_yscale("log"); a.set_title(t, loc="left"); a.legend(frameon=False, ncol=3); a.margins(x=0.12)
    fig.tight_layout(); fig.savefig(FIG / "final_11_telltale.png"); plt.close(fig)

    # 12 rolling windows
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.3))
    for f, ls, c, mk in ((0.0, "-", CZ, "o"), (0.3, "-", AZ, "s"), (0.5, "--", VM, "^"), (1.0, ":", PT, "D")):
        ax[0].plot(JB[f].index, JB[f].irr * 100, ls, marker=mk, ms=4, color=c, lw=1.6, label=f"{int(f * 100)}% M4UX")
        ax[1].plot(JB[f].index, JB[f].drawdown * 100, ls, marker=mk, ms=4, color=c, lw=1.6, label=f"{int(f * 100)}% M4UX")
    ax[0].set_title("IRR of every 10-year window", loc="left"); ax[1].set_title("Worst drawdown inside the window", loc="left")
    for a in ax:
        a.set_xlabel("window start year"); a.legend(frameon=False, ncol=2); a.set_ylabel("%")
    fig.tight_layout(); fig.savefig(FIG / "final_12_rolling_10y.png"); plt.close(fig)

    # 13 Monte Carlo
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.4))
    d = MC.loc[("historical", 10, 20)]
    ax[0].fill_between(x, d.p5, d.p95, color=AZ, alpha=0.15, lw=0, label="5th–95th percentile")
    ax[0].fill_between(x, d.p25, d.p75, color=AZ, alpha=0.30, lw=0, label="25th–75th")
    ax[0].plot(x, d.p50, "-o", color=AZ, lw=2, label="median")
    ax[0].axhline(130_000, color=PT, ls=":", lw=1.2, label=r"total contributed (\$130k)")
    ax[0].set_yscale("log"); ax[0].set_title("Final value after 10 years (historical edge)", loc="left", fontsize=10); ax[0].legend(frameon=False, fontsize=8)
    for name, ls, c, mk in (("historical", "-", AZ, "o"), ("half the edge", "--", VM, "s"), ("no edge", ":", PT, "^")):
        e = MC.loc[(name, 10, 20)]
        ax[1].plot(x[1:], e.p_wins.iloc[1:] * 100, ls, marker=mk, color=c, lw=1.8, label=SC[name])
        ax[2].plot(x, e.drawdown_med * 100, ls, marker=mk, color=c, lw=1.8, label=SC[name])
    ax[1].axhline(50, color="0.3", lw=0.8); ax[1].set_title("Chance of beating GDE/RSST alone in 10 years (%)", loc="left", fontsize=10)
    ax[2].set_title("Median max drawdown in 10 years (%)", loc="left", fontsize=10)
    for a in ax:
        a.set_xlabel("M4UX share (%)")
    ax[1].legend(frameon=False); ax[2].legend(frameon=False)
    fig.suptitle("Monte Carlo: 3,000 paths per scenario, block bootstrap of joint daily returns", x=0.01, ha="left", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "final_13_monte_carlo.png"); plt.close(fig)

    # 09 share drift
    fig, a = plt.subplots(figsize=(11, 4.2))
    for (t, s), ls, c in zip(D["drift"].items(), ("--", "-"), (VM, AZ)):
        a.plot(s * 100, ls, color=c, lw=1.5, label=t); end(a, s * 100, t)
    a.axhline(30, color=CZ, lw=2.5); a.set_ylabel("actual M4UX share (%)"); a.legend(frameon=False, ncol=2); a.margins(x=0.1)
    a.set_title("Target 30%: what the M4UX share actually does with and without a transfer rule", loc="left")
    fig.savefig(FIG / "final_09_share_drift.png"); plt.close(fig)

    # 14-15 bonds
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.4))
    b = BC[BC.start == "1988"]
    for bond, ls, c, mk in (("IEF", "-", AZ, "o"), ("TLT", "--", VM, "s"), ("ZROZ", ":", PT, "^"), ("BND", "-.", CZ, "D")):
        e = b[b.bond == bond]
        ax[0].plot(-e.drawdown * 100, e.irr * 100, ls, marker=mk, color=c, lw=1.6, ms=6, label=bond)
        ax[1].plot(e.C * 100, e.q_2022 * 100, ls, marker=mk, color=c, lw=1.6, ms=6, label=bond)
    base = TB.loc[0.3]
    ax[0].plot(-base.drawdown * 100, base.irr * 100, "*", color=PT, ms=14); ax[0].annotate("70/30, no bonds", (-base.drawdown * 100, base.irr * 100), xytext=(-8, 6), textcoords="offset points", ha="right", fontsize=9)
    ax[0].set_xlabel("max drawdown (%)"); ax[0].set_ylabel("IRR (% per year)"); ax[0].legend(frameon=False)
    ax[0].set_title("Which bond fund? M4UX fixed at 30%, bonds at 10/20/30/40%", loc="left", fontsize=10)
    ax[1].set_xlabel("bond share (%)"); ax[1].set_ylabel("%"); ax[1].legend(frameon=False)
    ax[1].set_title("Portfolio return in the 2022 bear market (Nov 2021–Dec 2022)", loc="left", fontsize=10)
    fig.tight_layout(); fig.savefig(FIG / "final_14_bond_choice.png"); plt.close(fig)
    panel4(TC, f"{BOND} share (%)", f"Adding {BOND}: bond share from 0% to 100%, the rest split 70/30 between GDE/RSST and M4UX", "15_sweep_bonds.png")


# ---------------------------------------------------------------- report
def p(v, d=1):
    return f"{v * 100:.{d}f}%"


def usd(v):
    return f"${v / 1e9:.2f}B" if v >= 1e9 else f"${v / 1e6:.1f}M" if v >= 1e6 else f"${v / 1e3:.0f}k"


def tab(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "|".join([":--"] + ["--:"] * (len(head) - 1)) + "|"] +
                     ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def report():
    D = pd.read_pickle(OUT / "cache.pkl")
    TB, TC, MC, MCB, BC, ST, info, bhs, rk = D["TB"], D["TC"], D["MC"], D["MCB"], D["BC"], D["ST"], D["info"], D["bh"], D["risk"]
    b0, b3, b1 = TB.loc[0.0], TB.loc[0.3], TB.loc[1.0]
    mh, mm, mn = (MC.loc[(s, 10, 20)] for s in ("historical", "half the edge", "no edge"))
    c2 = TC.loc[0.2]
    V = variants()
    v4, vx, vu, v3, v2, vz = (V.loc[k] for k in V.index)
    W = m4ux_w()
    wm = W.mean() / 100
    won = W.PSQ > 0
    L = []
    A = L.append
    A("# Final portfolio: 55 GDE / 45 RSST core with a 30% M4UX sleeve\n")
    A("*Produced by `scripts/portfolio/final_portfolio.py` (`data`, `figs`, `report`; `data` takes about 4 minutes); CSVs in `output/portfolio/final/`. "
      "It follows the [full study](01-full-study.md), where I re-ran ~2,000 public Composer strategies with realistic execution, the "
      "[Blend 4 optimization](02-blend4-optimization.md) that produced M4UX, and the [core portfolio with an M4UX sleeve](03-core-portfolio-m4ux.md), "
      "which models taxes. Those were about which rules survive and how the sleeve behaves after tax. This report is about the single portfolio I ended up running.*\n")
    A("## Summary\n")
    A("- **What I run:** 70% in a return-stacked core (**55% GDE / 45% RSST**) and 30% in **M4UX**, a tactical TQQQ sleeve.")
    A("- **M4UX** is the four-rule blend from the [Blend 4 optimization](02-blend4-optimization.md), one leverage step up, netted into **a single TQQQ position**. "
      "Whatever is not in TQQQ sits in ZROZ when ZROZ is above its 200-day average, otherwise in BIL. On the rare net-short days it holds PSQ.")
    T4 = sleeves()[1]
    f4 = T4[T4.period == next(iter(PERIODS))].set_index("strategy")
    A(f"- **Split into its four rules,** the best one alone did {p(f4.cagr.iloc[:4].max())} a year but with a {p(f4.loc[f4.cagr.iloc[:4].idxmax(), 'dd'], 0)} drawdown; "
      f"together, netted into M4UX: {p(f4.cagr.iloc[4])} and {p(f4.dd.iloc[4], 0)}. Section below, with charts for the last 10/20/30 years.")
    A("- Simulated with $10k at the start + $1k a month, 1988–2026, no taxes, 5 bps per trade, signal at the close and fill at the next open.")
    A(f"- **Core alone:** {p(b0.irr)} IRR, Sharpe {b0.sharpe:.2f}, max drawdown {p(b0.drawdown, 0)}. "
      f"**70/30 core/M4UX:** {p(b3.irr)} IRR, Sharpe {b3.sharpe:.2f}, max drawdown **{p(b3.drawdown, 0)}**.")
    A(f"- Return rises almost linearly with the M4UX share. **Drawdown is U-shaped:** lowest around 20–30%, {p(b1.drawdown, 0)} at 100%.")
    A(f"- **If M4UX's historical edge disappears completely, a 30% sleeve beats the core alone in only {p(mn.p_wins[0.3], 0)} of 10-year Monte Carlo paths.** "
      f"With half the edge: {p(mm.p_wins[0.3], 0)}. With all of it: {p(mh.p_wins[0.3], 0)}.")
    A(f"- Optional bonds: moving 20% of the portfolio into {BOND} cut max drawdown from {p(b3.drawdown, 0)} to {p(c2.drawdown, 0)} for about {(b3.irr - c2.irr) * 100:.1f} points of IRR.")
    A("- **Almost all of this is simulated history.** GDE and RSST have only a few years of live data. Caveats at the bottom.")
    A("\nNot financial advice.\n")

    # 2. the portfolio on one screen
    A("## The portfolio on one screen\n")
    A(tab(["Bucket", "Target", "What it holds"],
          [["Core", "70%", f"GDE {p(0.7 * 0.55, 1)} + RSST {p(0.7 * 0.45, 1)} of the portfolio"],
           ["M4UX", "30%", f"on average {p(0.3 * wm.TQQQ, 0)} TQQQ, {p(0.3 * wm.ZROZ, 0)} ZROZ, {p(0.3 * wm.BIL, 0)} BIL, {p(0.3 * wm.PSQ, 1)} PSQ of the portfolio"]]))
    A("\nThe rules, all of them:\n")
    A("```\nevery day after the close:\n  compute M4UX's target weights (next section), trade at the next open if a weight moved > 5 pp\n"
      "  if the M4UX share drifted more than 5 pp from 30%, transfer between M4UX and the core to get back to 30%\n"
      "on contribution day (first trading day of the month):\n  send the new money to whichever of GDE / RSST / M4UX is furthest below target\n"
      "never:\n  sell GDE to buy RSST or the other way around; contributions keep them near 55/45\n```\n")
    A("The core is the part I never touch. M4UX is the part that trades, about "
      f"{vu.trades:.0f} times a year. The 5 pp band is what keeps it at 30%; without it the sleeve takes over the account (more on that below).\n")

    # 3. core
    A("## The core: GDE + RSST\n")
    A("**Return stacking** means a fund gives you more than $1 of exposure per $1 invested, by holding the second asset through futures. "
      "You do not choose between stocks and a diversifier; you hold both on the same dollar. The cost is the financing rate embedded in the futures (roughly T-bills) plus the fund's fee.\n")
    A("- **GDE** (WisdomTree Efficient Gold Plus Equity Strategy Fund): 90% S&P 500 + 90% gold futures.")
    A("- **RSST** (Return Stacked U.S. Stocks & Managed Futures ETF): $1 of US large-cap equity + $1 of managed futures (trend following) per $1 invested, per the issuer.\n")
    A("[Figure 1: 01_return_stacking.png]\n")
    A("**Why 55/45?** It keeps the two diversifiers about the same size: 0.55 × 90% ≈ 50% gold and 0.45 × 100% = 45% managed futures, "
      "on top of roughly 95% stocks. So each $100 holds about $190 of exposure: stocks, plus two things that historically did not care much about stocks, and that do not move together either.\n")
    A(f"On its own, simulated back to 1988, the core did {p(b0.irr)} a year (IRR) with a {p(b0.drawdown, 0)} max drawdown (2008–09). "
      f"Holding QQQ with the same contributions: {p(bhs['QQQ']['irr'])} and {p(bhs['QQQ']['drawdown'], 0)}; SPY: {p(bhs['SPY']['irr'])} and {p(bhs['SPY']['drawdown'], 0)}.\n")

    # 4. M4 → M4UX
    A("## From M4 to M4UX\n")
    A("**M4.** The [full study](01-full-study.md) ended with a blend of four simple, public Composer rules, 25% each, trading only QQQ/QLD/SPY, short Treasuries and sometimes PSQ "
      "(Blend 4; I call it M4 here). First condition that is true wins:\n")
    A("```\nUP = SMA21(SPY) > SMA210(SPY)\n\n"
      "R1 Simple S&P 500      UP -> QQQ | RSI10(QQQ) < 30 -> QQQ | SPY > SMA31(SPY) -> QQQ | else cash\n"
      "R2 Pop Bot             RSI20(BND) <= RSI20(SPY) -> cash | RSI60(SPY) > 50 -> QLD\n"
      "                       | RSI200(IEF) < RSI200(TLT) -> QLD | else cash\n"
      "R3 Beat The Market V2  UP and (RSI10(QQQ) > 80 or RSI60(QQQ) > 60 or 7d vol(QQQ) > 3%) -> cash\n"
      "                       | UP -> QQQ | RSI10(QQQ) < 30 and RSI2(QQQ) < 30 -> QQQ\n"
      "                       | RSI10(QQQ) < 30 -> cash | SPY > SMA31(SPY) -> QQQ | else cash\n"
      "R4 QLD FTLT            SPY > SMA200 and RSI10(QQQ) > 81 -> PSQ | SPY > SMA200 -> QQQ\n"
      "                       | RSI10(QQQ) < 30 -> QLD | RSI10(SPY) < 30 -> SPY\n"
      "                       | QQQ < SMA20(QQQ) -> higher RSI10 of (PSQ, cash) | else QQQ\n```\n")
    A(f"Mostly unlevered (QLD shows up in only two branches), it did {p(v4.cagr)} a year with a {p(v4.dd, 0)} max drawdown since 1988 and {p(v4.cagr11)} / {p(v4.dd11, 0)} on the real ETFs since 2011.\n")
    A(f"**M4X.** Same signals, one leverage step up: QLD where a rule says QQQ, TQQQ where it says QLD, SSO where it says SPY. "
      f"That is six ETFs across four rules. Return goes to {p(vx.cagr)} and the drawdown to {p(vx.dd, 0)}; Sharpe barely moves ({vx.sharpe:.2f} vs {v4.sharpe:.2f}). "
      "That is the point of the last finding of the [Blend 4 optimization](02-blend4-optimization.md): the extra return is leverage.\n")
    A("**M4UX.** Four rules holding six ETFs is really one number: how much Nasdaq exposure the blend wants today. So I add it up and hold it with one fund:\n")
    A("```\nevery day after the close:\n  run R1..R4, 25% each\n  B = 2 x (weight in QQQ + SPY) + 3 x (weight in QLD) - (weight in PSQ)\n"
      f"  if B >= 0:   TQQQ = B / 3\n  else:        PSQ = -B        # net short, {p(won.mean())} of days\n"
      "  rest -> ZROZ if ZROZ > SMA200(ZROZ) else BIL\n  trade at the next open, only if some weight moved more than 5 pp\n```\n")
    A("[Figure 2: 02_m4ux_flow.png]\n")
    n, nz = ST.iloc[2], ST.iloc[3]
    A(f"Netting by itself changes nothing ({p(n.cagr)} vs {p(ST.iloc[1].cagr)} for M4X). Holding the exposure in TQQQ alone uses less capital for the same exposure than the QLD/TQQQ mix, "
      "and leaves more for the defensive leg. "
      f"The one change that moves the numbers is that leg: ZROZ when long Treasuries are above their 200-day average, BIL otherwise ({p(nz.cagr)} vs {p(n.cagr)}). "
      f"Result: {p(vu.cagr)} a year, Sharpe {vu.sharpe:.2f}, max drawdown {p(vu.dd, 0)} since 1988; {p(vu.cagr11)}, {vu.sharpe11:.2f} and {p(vu.dd11, 0)} on the real ETFs since 2011.\n")
    A("**Simpler versions.** The number after the dash is how many tickers it holds.\n")
    A(f"- **M4UX-3** drops PSQ (TQQQ, ZROZ, BIL) and sits in the defensive leg on net-short days. It costs {(vu.cagr - v3.cagr) * 100:.1f} points a year since 1988 "
      f"and {(vu.cagr11 - v3.cagr11) * 100:.1f} since 2011, with the same max drawdown. PSQ is active on only {p(won.mean())} of days, in short bursts, "
      f"but those are the bear markets: the 2022 bear went {v3.bear22 * 100:+.0f}% instead of {vu.bear22 * 100:+.0f}%. A perfectly reasonable choice if you want one ticker fewer.")
    A(f"- **M4UX-2** also drops ZROZ (TQQQ and BIL). It costs {(vu.cagr - v2.cagr) * 100:.1f} points a year since 1988 and {(vu.cagr11 - v2.cagr11) * 100:.1f} since 2011, "
      f"Sharpe {v2.sharpe:.2f} vs {vu.sharpe:.2f}. No surprises in any period: it is M4UX without the long-bond premium.")
    A(f"- **TQQQ + ZROZ always**, with no 200-day filter, is the version that fails. Its long-run numbers look best ({p(vz.cagr)} since 1988), "
      f"but in the 2022 bear it lost {p(-vz.bear22, 0)}: long bonds fell with stocks while rates went up. That is exactly what the filter is for.\n")
    A("I run the four-ticker version: the 200-day filter on ZROZ is where nearly all the improvement comes from, and PSQ is cheap insurance for the two bear markets where trend rules hurt most.\n")
    A(tab(["Version (no taxes)", "Tickers", "CAGR 1988–2026", "Sharpe", "Max DD", "CAGR 2011–2026 (real ETFs)", "Sharpe", "Max DD", "2022 bear", "Trades/yr"],
          [[k, t, p(r.cagr), f"{r.sharpe:.2f}", p(r.dd, 0), p(r.cagr11), f"{r.sharpe11:.2f}", p(r.dd11, 0), f"{r.bear22 * 100:+.0f}%", f"{r.trades:.0f}"]
           for (k, r), t in zip(V.iloc[:5].iterrows(), ("QQQ, QLD, SPY, PSQ, SHY, BIL", "QLD, TQQQ, SSO, PSQ, SHY, BIL", "TQQQ, PSQ, ZROZ, BIL", "TQQQ, ZROZ, BIL", "TQQQ, BIL"))]))
    A("\n(2022 bear = Nov 19, 2021 to Dec 28, 2022. Before 2011 the leveraged and inverse funds are simulated; see caveats.)\n")
    A("[Figure 3: 03_m4ux_steps.png]\n")
    A("**What did not help** (several hundred configurations, each checked in- and out-of-sample, with a paired block bootstrap and on pre-2011 data): "
      "reweighting the four rules (inverse vol, risk parity), volatility targeting, drawdown cut-offs, wider trade bands, gold or a momentum rotation as the defensive leg, "
      "a stronger hedge with SQQQ (nearly all of its gain was 2022), and swapping the Nasdaq funds for TECL, SOXL, ROM or USD.\n")

    # 5. composition
    A("## What M4UX holds over time\n")
    A("[Figure 4: 04_m4ux_composition.png]\n")
    dec = W.groupby((W.index.year // 10) * 10).mean() / 100
    dz = (W.ZROZ > 0).groupby((W.index.year // 10) * 10).mean()
    do = (W.TQQQ <= 0).groupby((W.index.year // 10) * 10).mean()
    A(tab(["Decade", "TQQQ", "ZROZ", "BIL", "PSQ", "Days with ZROZ as the defense", "Days fully out of TQQQ"],
          [[f"{max(y, 1988)}–{min(y + 9, W.index[-1].year) % 100:02d}", p(r.TQQQ, 0), p(r.ZROZ, 0), p(r.BIL, 0), p(r.PSQ, 1), p(dz[y], 0), p(do[y], 0)] for y, r in dec.iterrows()] +
          [["1988–2026", p(wm.TQQQ, 0), p(wm.ZROZ, 0), p(wm.BIL, 0), p(wm.PSQ, 1), p((W.ZROZ > 0).mean(), 0), p((W.TQQQ <= 0).mean(), 0)]]))
    A(f"\nOn average half of M4UX is TQQQ, which is about {wm.TQQQ * 3:.1f}x Nasdaq exposure for the sleeve. The rest is the defensive leg, "
      f"in ZROZ on {p((W.ZROZ > 0).mean(), 0)} of days. The sleeve is rarely all-in or all-out: the four rules disagree often, and that is where the smoothing comes from.\n")

    # 5b. the four rules as sleeves
    E, ST4, CR4 = sleeves()
    rules = list(RULE_NAMES.values())
    A("## Inside M4UX: the four rules as four sleeves\n")
    A("M4UX is four rules at 25% each, so each rule can also be run on its own, built the same way: where a rule says QQQ or SPY, "
      "hold 2/3 TQQQ and 1/3 in the defensive leg; QLD becomes all TQQQ; PSQ stays PSQ; cash goes to the defensive leg (ZROZ above its 200-day average, else BIL). "
      "Holding the four sleeves at 25% each is M4UX without netting the PSQ hedge against the long positions.\n")
    A("[Figure 5: 05_sleeves.png]\n")
    g4 = lambda per, c, k: ST4[(ST4.period == per) & (ST4.strategy == c)][k].iloc[0]   # noqa: E731
    per = list(PERIODS)
    A(tab(["No taxes, 5 bps", "CAGR full", "Sharpe full", "Max DD full"] + [f"CAGR {x.lower()}" for x in per[1:]] + ["Max DD last 10y"],
          [[c, p(g4(per[0], c, "cagr")), f"{g4(per[0], c, 'sharpe'):.2f}", p(g4(per[0], c, "dd"), 0)] + [p(g4(x, c, "cagr")) for x in per[1:]] +
           [p(g4(per[-1], c, "dd"), 0)] for c in E.columns]))
    best = {x: ST4[(ST4.period == x) & ST4.strategy.isin(rules)].set_index("strategy").cagr.idxmax().split(" ")[0] for x in per}
    off = CR4.where(~np.eye(4, dtype=bool))
    r2 = off.loc[rules[1]].drop(rules[1])
    rest = off.drop(index=rules[1], columns=rules[1]).stack()
    full = ST4[(ST4.period == per[0]) & ST4.strategy.isin(rules)]
    lead = (f"{next(iter(best.values()))} has the highest CAGR of the four in every window. " if len(set(best.values())) == 1 else
            f"Best single rule by CAGR: {', '.join(f'{v} ({k.lower()})' for k, v in best.items())}. ")
    A(f"\n{lead}"
      f"The rules are far from interchangeable: R2 (Pop Bot) has a daily correlation of only {r2.min():.2f}–{r2.max():.2f} with the others, "
      f"while R1, R3 and R4 sit at {rest.min():.2f}–{rest.max():.2f}. "
      f"That is why M4UX ({p(g4(per[0], E.columns[-1], 'cagr'))}) ends up above the average of the four sleeves' CAGRs ({p(full.cagr.mean())}), "
      f"with a max drawdown of {p(g4(per[0], E.columns[-1], 'dd'), 0)} against {p(full.dd.max(), 0)} to {p(full.dd.min(), 0)} for the rules alone.\n")
    A(f"So why not just run R4? Because it also has deeper drawdowns than M4UX "
      f"({p(g4(per[0], rules[3], 'dd'), 0)} over the full period, {p(g4(per[-1], rules[3], 'dd'), 0)} in the last 10 years), "
      "and picking the best of four backtests is exactly the mistake the [full study](01-full-study.md) measured. I keep 25% each.\n")
    DR = drop_rule()
    d0, d2 = DR.iloc[0], DR.iloc[1]
    A(f"**And why not drop R2, the weakest rule alone?** I tested it: the same M4UX built from three rules at 33% each, same netting, same defensive leg.\n")
    A(tab(["No taxes, 5 bps"] + list(DR.index),
          [["CAGR 1988–2026"] + [p(v) for v in DR.cagr], ["Sharpe 1988–2026"] + [f"{v:.2f}" for v in DR.sharpe],
           ["Max DD, last 10 years"] + [p(v, 0) for v in DR.dd10], ["2000–02"] + [p(v, 0) for v in DR.q2000],
           ["2022 bear"] + [f"{v * 100:+.0f}%" for v in DR.q2022], ["CAGR 2011–2026 (real ETFs)"] + [p(v) for v in DR.cagr11],
           ["Sharpe 2011–2026"] + [f"{v:.2f}" for v in DR.sharpe11]]))
    A(f"\nWithout R2 the long-run CAGR goes up ({p(d2.cagr)} vs {p(d0.cagr)}), and almost all of that is 2000–02 "
      f"({p(d2.q2000, 0)} vs {p(d0.q2000, 0)}), a simulated period with fills at the close. Everything else gets worse: Sharpe {d2.sharpe:.2f} vs {d0.sharpe:.2f}, "
      f"the last 10 years' drawdown {p(d2.dd10, 0)} vs {p(d0.dd10, 0)}, the 2022 bear {d2.q2022 * 100:+.0f}% vs {d0.q2022 * 100:+.0f}%, "
      f"and on the real ETFs since 2011 a Sharpe of {d2.sharpe11:.2f} vs {d0.sharpe11:.2f}. In a paired block bootstrap the three-rule version beat M4UX on Sharpe "
      f"in only {p(d2.bs_sharpe, 0)} of resamples. R2 is the worst rule alone and the most useful one inside the blend: it is the one that disagrees with the others, "
      "and that is what held up in 2022. (Dropping R4 instead loses on return almost everywhere.)\n")
    A("Cross-check: I rebuilt the four sleeves as tactical strategies on testfol.io (ZROZ always as the cash leg, trades at the close). Before 2011, where both simulations trade at the close, "
      "R1, R3 and R4 come out close to mine; R2, which runs on bond RSIs, does a few points a year better on testfol, so treat its long-run number with some care.\n")

    # 6. how much
    A("## How much M4UX? Every split from 0% to 100%\n")
    A("Same rules as above with the M4UX target B set from 0% to 100%; the core takes the rest, 55/45.\n")
    A("[Figure 6: 06_sweep_m4ux.png]\n")
    A(tab(["M4UX share", "Final value", "IRR", "Sharpe", "Max DD", "Worst year", "Transfers/yr", "IRR since 2000", "Max DD since 2000"],
          [[f"{int(f * 100)}%", usd(TB.final[f]), p(TB.irr[f]), f"{TB.sharpe[f]:.2f}", p(TB.drawdown[f], 0), p(TB.worst_year[f], 0), f"{TB.transfers_year[f]:.1f}",
            p(TB['2000_irr'][f]), p(TB['2000_drawdown'][f], 0)] for f in FS]))
    A(f"\nTotal contributed: {usd(b0.contributed)}. \"Since 2000\" restarts the whole simulation in January 2000, where the RSST series needs no reconstruction.\n")
    A("[Figure 7: 07_risk_return.png]\n")
    A(f"- **Return is close to linear:** about {(b1.irr - b0.irr) * 10:.1f} points of IRR per 10 points of M4UX.")
    A(f"- **Drawdown is U-shaped.** The core's worst was 2008–09 and M4UX's was 2000–02, so a moderate mix had a shallower worst case ({p(TB.drawdown.max(), 0)} at {int(TB.drawdown.idxmax() * 100)}%) than either side alone.")
    A(f"- **Sharpe flattens out around 50%** ({TB.sharpe[0.5]:.2f} vs {b1.sharpe:.2f} at 100%). Past that you buy return with drawdown, one for one.")
    A("- **I picked 30%** because it keeps the max drawdown at or below the core's, the level I had already accepted.\n")
    A("[Figure 8: 08_equity.png]\n")
    dr = D["drift"]["no transfers"]
    A("**The transfer rule matters more than how you route contributions.** I tested fixed-split contributions vs \"send it to the laggard\", and transfers never / annually / on a ±5 pp band. "
      "Contribution routing made no measurable difference and annual vs band was a statistical tie. "
      f"**Never transferring is a different portfolio:** M4UX compounds much faster than the core, so a \"30%\" sleeve drifted to {p(dr.iloc[-1], 0)} of the account "
      f"(average {p(dr.mean(), 0)}). The return looks great because it quietly became mostly M4UX, with M4UX's drawdown.\n")
    A("[Figure 9: 09_share_drift.png]\n")

    # 7. stress tests
    A("## Stress tests\n")
    A("**Drawdowns**, time-weighted so contributions do not hide them.\n")
    A("[Figure 10: 10_drawdowns.png]\n")
    A(tab(["M4UX share"] + list(CR.values()), [[f"{int(f * 100)}%"] + [p(TB[f"q_{c}"][f], 0) for c in CR] for f in (0.0, 0.3, 0.5, 1.0)]))
    A("\n(Peak-to-trough windows of the S&P 500. 2022 is Nov 2021 to Dec 2022.)\n")
    A("**Telltale charts.** Value of 70/30 divided by the value of a benchmark. Above 1 means ahead; the slope tells you who is winning at that moment.\n")
    A("[Figure 11: 11_telltale.png]\n")
    A("The honest part of that chart is the late 1990s: against QQQ the ratio fell for years and only recovered in the crash. Anyone running this would have spent the dot-com bubble feeling stupid. "
      "The same happens against TQQQ in every strong bull run.\n")
    A(f"**Rolling 10-year windows** ({len(D['JB'][0.0])} start years, {D['JB'][0.0].index[0]}–{D['JB'][0.0].index[-1]}). Here $1k a month actually matters relative to the balance.\n")
    A("[Figure 12: 12_rolling_10y.png]\n")
    A(tab(["M4UX share", "Median IRR", "Worst IRR", "Median max DD", "Worst max DD", "Median final", "Worst final", "Windows beating 0%"],
          [[f"{int(f * 100)}%", p(TB.j10_irr_med[f]), p(TB.j10_irr_worst[f]), p(TB.j10_drawdown_med[f], 0), p(TB.j10_drawdown_worst[f], 0), usd(TB.j10_final_med[f]),
            usd(TB.j10_final_worst[f]), "" if f == 0 else p(TB.j10_wins[f], 0)] for f in (0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 1.0)]))
    A("\n($130k contributed per window.)\n")
    A("**Monte Carlo.** 3,000 paths per scenario. Daily returns of the core and of M4UX are resampled *together* in blocks averaging 20 days, so their correlation in crashes is preserved. "
      "Each path replays the monthly contribution and the band. Three scenarios:\n")
    A("- **Historical edge:** returns as they were.")
    A(f"- **Half the edge:** take away half of what M4UX earned above the core ({p(D['edge'] * 252 / 2)} a year).")
    A(f"- **No edge:** take away all of it ({p(D['edge'] * 252)} a year). M4UX then earns the same as the core, with its own volatility.\n")
    A("[Figure 13: 13_monte_carlo.png]\n")
    A(tab(["30% M4UX, 10 years", "Final 5th pct", "Median", "95th pct", "Median max DD", "Chance of DD worse than 40%", "Chance of beating core alone"],
          [[SC[s], usd(d.p5[0.3]), usd(d.p50[0.3]), usd(d.p95[0.3]), p(d.drawdown_med[0.3], 0), p(d.p_dd40[0.3], 0), p(d.p_wins[0.3], 0)]
           for s, d in (("historical", mh), ("half the edge", mm), ("no edge", mn))] +
          [["core alone", usd(mh.p5[0.0]), usd(mh.p50[0.0]), usd(mh.p95[0.0]), p(mh.drawdown_med[0.0], 0), p(mh.p_dd40[0.0], 0), ""]]))
    A("\nThis is the table I would look at before relying on any of this. The sleeve is a bet that the rules keep *some* edge. With none, it is a slightly losing bet with more drawdown. "
      "And resampling the past cannot invent a crisis that never happened.\n")
    A(f"**Risk.** Daily correlation between the core and M4UX: {rk['corr']:.2f} ({rk['corr_down']:.2f} on days the core falls). Annual volatility: core {p(rk['vol_core'], 0)}, "
      f"M4UX {p(rk['vol_m4ux'], 0)}, 70/30 {p(rk['vol_30'], 0)}. Both are long US stocks; the diversification comes from *when* M4UX is out of the market, not from being a different asset.\n")

    # 8. bonds
    A("## Bonds, if you want them\n")
    A(f"Optional. If {p(b3.drawdown, 0)} (or the {p(mh.drawdown_p5[0.3], 0)} that the worst 5% of Monte Carlo paths saw) is more than you can sit through, add a third bucket of US Treasuries. "
      "I tested four bond funds at 10/20/30/40% of the portfolio, with M4UX fixed at 30%:\n")
    A("[Figure 14: 14_bond_choice.png]\n")
    b88 = BC[BC.start == "1988"]
    A(tab(["Bond fund", "20% bonds: IRR", "Max DD", "Worst year", "2022", "40% bonds: IRR", "Max DD", "Worst year", "2022"],
          [[bd] + [v for c in (0.2, 0.4) for r in [b88[(b88.bond == bd) & (b88.C == c)].iloc[0]]
                   for v in (p(r.irr), p(r.drawdown, 0), p(r.worst_year, 0), p(r.q_2022, 0))] for bd in cm.BONDS]))
    A(f"\nNo bonds, for comparison: {p(b3.irr)} IRR, {p(b3.drawdown, 0)} max drawdown, {p(b3.worst_year, 0)} worst year, {p(b3['q_2022'], 0)} in 2022.\n")
    A(f"ZROZ is the most capital-efficient at small sizes but makes 2022 and the worst year much worse at 40%. TLT sits in between; BND behaves like IEF. "
      f"**I would use {BOND}:** about as much drawdown removed as the long bonds at 30–40%, without turning 2022 into a second problem.\n")
    A(f"[Figure 15: 15_sweep_bonds.png]\n")
    A(tab([f"{BOND} share", "Core / M4UX / bonds", "IRR", "Sharpe", "Max DD", "Worst year", "2000-02", "2007-09", "2022"],
          [[f"{int(c * 100)}%", f"{70 * (1 - c):.0f} / {30 * (1 - c):.0f} / {100 * c:.0f}", p(TC.irr[c]), f"{TC.sharpe[c]:.2f}", p(TC.drawdown[c], 0),
            p(TC.worst_year[c], 0), p(TC["q_2000–02"][c], 0), p(TC["q_2007–09"][c], 0), p(TC["q_2022"][c], 0)] for c in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5)]))
    m1, m2 = MCB[(MCB.scenario == "historical") & (MCB.portfolio == "70/30/0")].iloc[0], MCB[(MCB.scenario == "historical") & (MCB.portfolio == "50/30/20")].iloc[0]
    n2 = MCB[(MCB.scenario == "no edge") & (MCB.portfolio == "50/30/20")].iloc[0]
    A(f"\nIn the 10-year Monte Carlo, 50/30/20 (core/M4UX/{BOND}) has a median max drawdown of {p(m2.dd_med, 0)} against {p(m1.dd_med, 0)} for 70/30/0, "
      f"and a {p(m2.p_dd40, 0)} chance of a drawdown worse than 40% against {p(m1.p_dd40, 0)}. Median final value: {usd(m2.p50)} vs {usd(m1.p50)}. "
      f"It still beats the core alone in {p(m2.p_beats, 0)} of paths with the historical edge and {p(n2.p_beats, 0)} with no edge. "
      "With a bond bucket I also rebalance core vs bonds when either drifts 5 pp from target.\n")

    # 9. caveats
    A("## Caveats\n")
    A("- **Simulated funds.** GDE is live since March 2022 and RSST since September 2023. Before that I use testfol.io's GDESIM and RSSTSIM. RSSTSIM only goes back to 2000, so for 1988–1999 I rebuilt it as "
      f"SPYSIM + KMLMSIM − cash; over 2000–2026 that reconstruction has a {info['daily correlation']:.2f} daily correlation with RSSTSIM and a {p(info['tracking error p.a.'])} tracking error. "
      "That is mediocre, which is why the sweep also shows results starting in 2000. Managed-futures index history before late 2020 is itself a backtest.")
    A("- **Simulated leverage before 2011.** QLD/TQQQ/PSQ before inception are modeled as L × index − (L − 1) × T-bill − a drag calibrated on the live period, "
      "and the orders fill at the signal's own close (no opening price). From 2011 on it is the real next open.")
    A("- **Selection bias, again.** M4 came out of ~2,000 backtests, and M4UX out of several hundred more configurations on top of it. Some of the edge is luck. "
      "That is what the \"half\" and \"no edge\" scenarios are for.")
    A(f"- **TQQQ's whole real life is a bull market.** Everything before 2010 is a model. The [full study](01-full-study.md) showed plain 3x does not survive 2000–2002; in simulation M4UX alone lost {p(-TB['q_2000–02'][1.0], 0)} in that window because its trend filters were mostly out.")
    A("- **Taxes are not in these numbers.** M4UX realizes gains dozens of times a year. In a taxable account that costs real return; in a tax-advantaged one, ignore this.")
    A("- **Costs:** 5 bps per trade, nothing for slippage on size.")
    A("- **A fixed $1k contribution is not inflation-adjusted** and stops mattering after 15–20 years; the 10-year windows cover the period where it does.\n")
    A("Data: Alpaca (ETF prices), testfol.io (long simulated series), FRED (yields). Simulator: the `tbt` package of this repository.\n")
    txt = re.sub(r"\[Figure (\d+): ([\w.]+)\]", r"![Figure \1](figures/final_\2)", "\n".join(L))   # embedded image, path relative to the report
    Path("reports/06-final-portfolio.md").write_text(txt + "\n", encoding="utf-8")
    print(f"06-final-portfolio.md: {len(' '.join(L).split())} words")


if __name__ == "__main__":
    for c in sys.argv[1:] or ["data", "figs", "report"]:
        {"data": data, "figs": figs, "report": report}[c]()
