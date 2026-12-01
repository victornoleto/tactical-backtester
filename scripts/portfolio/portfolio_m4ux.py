"""Long-term core (55 GDE / 45 RSST) + M4UX sleeve, with monthly contributions. 1988 → 2026, after tax.

    uv run python -m scripts.portfolio.portfolio_m4ux

Three buckets: GDE, RSST and M4UX. Compares where the contribution goes and when to transfer between sleeve and core.
Reuses _Book (shares, average price, tax), PortRun and PortResult from tbt/portfolio.py.
"""
from __future__ import annotations

import itertools
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from tbt import portfolio as pf
from scripts.blend4 import m4ux
from scripts.blend4 import optimize_blend4 as m

warnings.filterwarnings("ignore")
OUT = Path("output/portfolio/m4ux")
CORE0 = np.array([0.55, 0.45])         # GDE, RSST
BONDS = ("IEF", "TLT", "ZROZ", "BND")
COST, TAX, MINCH = 5 / 1e4, 0.15, 0.05


def run(P, start, end=None, *, f=0.2, contrib_mode="fixed", transfer="never", band=0.05, core_sell=None, initial=10_000.0,
        contrib=1_000.0, tax=TAX, cost=COST, core_w=None, core_cols=("GDE", "RSST")) -> pf.PortRun:
    """contrib_mode: fixed (f of the contribution always goes to M4UX) | balance (goes to the bucket furthest below target).
    transfer: never | band | annual (M4UX ↔ core, selling). core_sell: band (in p.p. of the core) beyond
    which GDE × RSST is rebalanced by selling; None = only with contributions."""
    idx = P["idx"][(P["idx"] >= pd.Timestamp(start)) & (P["idx"] <= (pd.Timestamp(end) if end else P["idx"][-1]))]
    sl = P["idx"].get_indexer(idx)
    W, O, C = (P[k][sl] for k in ("W", "O", "C"))
    Oc = np.column_stack([P["core"][t][0][sl] for t in core_cols])
    Cc = np.column_stack([P["core"][t][1][sl] for t in core_cols])
    CORE = np.asarray(CORE0 if core_w is None else core_w, float)       # weights of the non-M4UX side
    CORE = CORE / CORE.sum()
    n, k = W.shape
    years, months = idx.year.to_numpy(), idx.month.to_numpy()
    EX = np.where(np.isfinite(O) & (O > 0), O, C)
    EXc = np.where(np.isfinite(Oc) & (Oc > 0), Oc, Cc)
    rs, rc = {}, {}
    S, K = pf._Book(k, cost, initial * f, rs), pf._Book(len(CORE), cost, initial * (1 - f), rc)
    EQ, SV, KV, FL = np.empty(n), np.empty(n), np.empty(n), np.zeros(n)
    taxes, reb, moved, last, pending = [], 0, 0.0, None, None
    for i in range(n):
        y = int(years[i])
        if i > 0 and years[i] != years[i - 1] and tax > 0:                    # previous year's tax
            py = int(years[i - 1])
            gs, gc = rs.get(py, 0.0), rc.get(py, 0.0)
            t = tax * max(0.0, gs + gc)
            taxes.append({"year": py, "tax": t})
            if t > 0:
                ps, pc = max(gs, 0.0), max(gc, 0.0)
                ts = t * ps / (ps + pc)
                for book, tt, px in ((S, ts, np.nan_to_num(EX[i])), (K, t - ts, np.nan_to_num(EXc[i]))):
                    if tt > 0:
                        tt = min(tt, book.value(px) * (1 - cost))
                        book.raise_cash(tt, px, y)
                        book.cash -= tt
        if f > 0:                                                             # M4UX orders (next open)
            if pending is not None and pending[1]:
                S.rebalance_to(pending[0], EX[i], y)
            do = last is None or np.abs(W[i] - last).max() > MINCH
            if do:
                last = W[i]
            pending = (W[i], do)
        cl, clc = np.nan_to_num(C[i]), np.nan_to_num(Cc[i])
        if i == 0 and f < 1:
            amt, K.cash = K.cash, 0.0
            K.put_in(amt, clc, CORE)
        month = i > 0 and months[i] != months[i - 1]
        if month and contrib > 0:                                             # contribution on the 1st trading day of the month
            sv, cv = S.value(cl), K.sh * clc
            tot = sv + cv.sum() + contrib
            if f <= 0:
                a_s = 0.0
            elif f >= 1:
                a_s = contrib
            elif contrib_mode == "fixed":
                a_s = contrib * f
            else:                                                             # three buckets, by shortfall
                d = np.maximum(0.0, np.array([f * tot - sv, *((1 - f) * CORE * tot - cv)]))
                a_s = contrib * d[0] / d.sum() if d.sum() > 0 else contrib * f
            a_c = contrib - a_s
            S.put_in(a_s, cl)
            if a_c > 0:
                d = np.maximum(0.0, CORE * (cv.sum() + a_c) - cv)             # within the core, also by shortfall
                K.put_in(a_c, clc, d / d.sum() if d.sum() > 0 else CORE)
            FL[i] = contrib
        if month and core_sell is not None and f < 1:                         # GDE × RSST selling
            cv = K.sh * clc
            if cv.sum() > 0 and np.abs(cv / cv.sum() - CORE).max() > core_sell:
                K.rebalance_to(CORE, clc, y)
        if 0 < f < 1 and i > 0 and transfer != "never":                         # M4UX ↔ core
            sv, kv = S.value(cl), K.value(clc)
            tot = sv + kv
            new_year = years[i] != years[i - 1]
            if tot > 0 and ((transfer == "annual" and new_year) or (transfer == "band" and abs(sv / tot - f) > band)):
                x = sv - f * tot
                if x > 0:
                    K.put_in(S.take_out(x, cl, y), clc)
                else:
                    S.put_in(K.take_out(-x, clc, y), cl)
                reb += 1
                moved += abs(x)
        SV[i], KV[i] = S.value(cl), K.value(clc)
        EQ[i] = SV[i] + KV[i]
    ly = int(years[-1])
    unreal = float((S.sh * (cl * (1 - cost) - S.avg)).sum() + (K.sh * (clc * (1 - cost) - K.avg)).sum())
    fee = float(((S.sh * cl).sum() + (K.sh * clc).sum()) * cost)
    liq = EQ[-1] - fee - tax * max(0.0, rs.get(ly, 0.0) + rc.get(ly, 0.0) + unreal)
    taxes.append({"year": ly, "tax": tax * max(0.0, rs.get(ly, 0.0) + rc.get(ly, 0.0))})
    return pf.PortRun(pd.Series(EQ, idx), pd.Series(SV, idx), pd.Series(KV, idx), pd.DataFrame(taxes), liq, reb,
                      S.orders + K.orders, moved, pd.Series(FL, idx))


def load_data():
    dl, info = m4ux.panel()
    W = m4ux.weights(dl)
    W = W.loc[:, (W != 0).any()]
    tk = list(W.columns)
    return {"idx": dl.C.index, "W": W.to_numpy(float), "O": dl.O[tk].to_numpy(float), "C": dl.C[tk].to_numpy(float),
            "core": {t: (dl.O[t].to_numpy(float), dl.C[t].to_numpy(float)) for t in ("GDE", "RSST") + BONDS}, "rf": dl.rf,
            "tk": tk, "dl": dl, "Wdf": W}, info


def measures(r: pf.PortRun, rf) -> dict:
    s = pf.PortResult("x", r, r).stats("net", rf)
    sh = (r.sleeve / r.equity).iloc[21:]
    yrs = (r.equity.index[-1] - r.equity.index[0]).days / 365.25
    return {"final": s["final_liq"], "contributed": s["contributed"], "irr": s["irr_liq"], "unit_return": s["cagr"],
            "sharpe": s["sharpe"], "drawdown": s["max_dd"], "worst_year": s["worst_year"], "sleeve_mean": float(sh.mean()),
            "sleeve_min": float(sh.min()), "sleeve_max": float(sh.max()), "tax": s["tax_paid"],
            "transfers_year": r.rebalances / yrs, "orders_year": r.orders / yrs}


def abc(a: float, b: float, c: float, bond: str = "IEF", **kw) -> dict:
    """run() arguments for A in GDE/RSST (55/45), B in M4UX and C in the bond ETF."""
    if a + c <= 1e-9:
        return dict(f=1.0, **kw)
    base = dict(f=b, core_w=[a * 0.55, a * 0.45, c], core_cols=("GDE", "RSST", bond), **kw)
    if b > 0:
        base = {"contrib_mode": "balance", "transfer": "band", **base}
    return base


def label(f, ap, tr):
    return f"{int(f * 100)}% | contribution {ap} | transfer {tr}"


def check(P):
    """100% sleeve × tbt.sim; 0% sleeve with monthly rebalancing by selling × monthly 55/45 return."""
    dl = P["dl"]
    a = run(P, m4ux.START, f=1.0, contrib=0.0, initial=100_000.0)
    b = m._st(P["Wdf"], dl, m4ux.START, None)
    ra, rb = a.equity.pct_change().dropna(), b["_net"].pct_change().dropna()
    print(f"100% sleeve: annual return {pf.curve_stats(a.equity)['cagr']:.4f} × tbt.sim {pf.curve_stats(b['_net'])['cagr']:.4f}"
          f" | daily correlation {ra.corr(rb):.5f}")
    c = run(P, "2000-01-03", f=0.0, contrib=0.0, core_sell=0.0, tax=0.0, cost=0.0)
    R = dl.C[["GDE", "RSST"]].loc["2000-01-03":].pct_change().fillna(0.0)
    w, v, mo = CORE0.copy(), [1.0], R.index.month.to_numpy()
    for i in range(1, len(R)):                                # 55/45 rebalanced on the 1st trading day of the month (close)
        g = w * (1 + R.iloc[i].to_numpy())
        v.append(v[-1] * g.sum())
        w = CORE0.copy() if mo[i] != mo[i - 1] else g / g.sum()
    yrs = (R.index[-1] - R.index[0]).days / 365.25
    print(f"0% sleeve, 2000 →: annual return {pf.curve_stats(c.equity)['cagr']:.4f} × direct calculation {v[-1] ** (1 / yrs) - 1:.4f}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    P, info = load_data()
    rf = P["rf"]
    check(P)
    pd.Series({k: str(np.round(v, 4)) for k, v in info.items()}).to_csv(OUT / "rsst_v2_fit.csv", header=["value"])
    cfgs = [("pure core (55 GDE / 45 RSST)", dict(f=0.0)), ("pure M4UX", dict(f=1.0))]
    cfgs += [(label(f, ap, tr), dict(f=f, contrib_mode=ap, transfer=tr)) for f, ap, tr in
             itertools.product((0.1, 0.2, 0.3), ("fixed", "balance"), ("never", "band", "annual"))]
    runs = {k: run(P, m4ux.START, **kw) for k, kw in cfgs}
    T = pd.DataFrame({k: measures(r, rf) for k, r in runs.items()}).T
    # 10-year windows, starting in January of each year
    starts = [f"{y}-01-01" for y in range(1988, 2017)]
    jan = {}
    for k, kw in cfgs:
        rr = [measures(run(P, s, f"{int(s[:4]) + 9}-12-31", **kw), rf) for s in starts]
        d = pd.DataFrame(rr, index=[s[:4] for s in starts])
        jan[k] = d
        T.loc[k, ["j10_irr_med", "j10_irr_worst", "j10_drawdown_med", "j10_drawdown_worst", "j10_final_med", "j10_final_worst",
                  "j10_sleeve_max"]] = [d.irr.median(), d.irr.min(), d.drawdown.median(), d.drawdown.min(), d["final"].median(),
                                        d["final"].min(), d.sleeve_max.max()]
    pd.concat(jan).to_csv(OUT / "windows_10y.csv")
    # paired bootstrap of the unit against the simplest rule for each sleeve (fixed contribution, no transfer)
    for k, kw in cfgs:
        if kw["f"] in (0.0, 1.0):
            continue
        base = label(kw["f"], "fixed", "never")
        if k == base:
            continue
        b = m.bootstrap(runs[k].unit.pct_change().dropna(), runs[base].unit.pct_change().dropna(), rf)
        T.loc[k, ["bs_sharpe", "bs_drawdown", "bs_accept"]] = [b["bs_p_sh"], b["bs_p_dd"], b["bs_p_accept"]]
        T.loc[k, ["d_sharpe", "d_drawdown"]] = [T.at[k, "sharpe"] - T.at[base, "sharpe"], T.at[k, "drawdown"] - T.at[base, "drawdown"]]
    T.to_csv(OUT / "rules.csv")
    pd.set_option("display.width", 330, "display.max_columns", 60, "display.max_rows", 100)
    print(T.round(3).to_string())
    pd.to_pickle({k: (r.equity, r.sleeve, r.flows) for k, r in runs.items()}, OUT / "curves.pkl")
    return P, runs, T


def extras():
    """Pairwise comparisons between the rules that hold the sleeve at target, subperiods and figures."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    P, _ = load_data()
    rf = P["rf"]
    R = lambda **kw: run(P, kw.pop("start", m4ux.START), kw.pop("end", None), **kw)  # noqa: E731
    u = lambda r: r.unit.pct_change().dropna()                                        # noqa: E731
    rows = []
    for f in (0.1, 0.2, 0.3):
        base = R(f=f, contrib_mode="fixed", transfer="annual")
        alts = {"balanced contribution (annual)": dict(contrib_mode="balance", transfer="annual"),
                "5 p.p. band (fixed contribution)": dict(contrib_mode="fixed", transfer="band"),
                "5 p.p. band + balanced contribution": dict(contrib_mode="balance", transfer="band"),
                "10 p.p. band + balanced contribution": dict(contrib_mode="balance", transfer="band", band=0.10),
                "5 p.p. band + balanced + GDE×RSST selling at 5 p.p.": dict(contrib_mode="balance", transfer="band", core_sell=0.05)}
        mb = measures(base, rf)
        rows.append({"sleeve": f, "rule": "BASE: fixed contribution + annual transfer", **mb})
        for k, kw in alts.items():
            r = R(f=f, **kw)
            b = m.bootstrap(u(r), u(base), rf)
            mm = measures(r, rf)
            rows.append({"sleeve": f, "rule": k, **mm, "d_sharpe": mm["sharpe"] - mb["sharpe"], "d_drawdown": mm["drawdown"] - mb["drawdown"],
                         "d_irr": mm["irr"] - mb["irr"], "bs_sharpe": b["bs_p_sh"], "bs_drawdown": b["bs_p_dd"], "bs_accept": b["bs_p_accept"]})
    A = pd.DataFrame(rows)
    A.to_csv(OUT / "pairs.csv", index=False)
    print(A[["sleeve", "rule", "final", "irr", "sharpe", "drawdown", "worst_year", "sleeve_min", "sleeve_max", "tax", "transfers_year",
             "d_irr", "d_sharpe", "d_drawdown", "bs_sharpe", "bs_drawdown", "bs_accept"]].round(3).to_string(index=False))
    # sleeve × pure core, by start period (rule: balance + band)
    rows = []
    for ini in ("1988-01-04", "2000-01-03", "2011-02-23", "2019-01-02"):
        core = R(f=0.0, start=ini)
        for f in (0.0, 0.1, 0.2, 0.3):
            r = core if f == 0 else R(f=f, contrib_mode="balance", transfer="band", start=ini)
            mm = measures(r, rf)
            b = m.bootstrap(u(r), u(core), rf) if f else {}
            rows.append({"start": ini[:4], "sleeve": f, **{k: mm[k] for k in ("final", "irr", "sharpe", "drawdown", "worst_year")},
                         "bs_sharpe": b.get("bs_p_sh"), "bs_drawdown": b.get("bs_p_dd"), "bs_accept": b.get("bs_p_accept")})
    B = pd.DataFrame(rows)
    B.to_csv(OUT / "sleeve_by_period.csv", index=False)
    print(B.round(3).to_string(index=False))
    # figures
    core, r20, r20n = R(f=0.0), R(f=0.2, contrib_mode="balance", transfer="band"), R(f=0.2, contrib_mode="balance", transfer="never")
    fig, ax = plt.subplots(3, 1, figsize=(11, 9.5), sharex=True, gridspec_kw={"height_ratios": [2, 1, 1]})
    for r, ls, lw, c, lab in ((core, "-", 2.8, "0.65", "55 GDE / 45 RSST only"), (r20, "-", 1.3, "0.0", "20% M4UX, balanced contribution + 5 p.p. band"),
                              (r20n, "--", 1.1, "0.0", "20% M4UX, no transfer")):
        ax[0].plot(r.equity, ls, lw=lw, color=c, label=lab)
        ax[1].plot(r.unit / r.unit.cummax() - 1, ls, lw=lw, color=c)
        if r is not core:
            ax[2].plot(r.sleeve / r.equity, ls, lw=lw, color=c)
    ax[2].axhline(0.2, color="0.65", lw=2.8)
    ax[0].set_yscale("log"); ax[0].legend(frameon=False)
    ax[0].set_title("10,000 initial + 1,000 per month, after tax", loc="left")
    ax[0].set_ylabel("equity (US$)"); ax[1].set_ylabel("unit drawdown"); ax[2].set_ylabel("actual M4UX sleeve")
    for x in ax:
        x.grid(alpha=.3)
    fig.tight_layout(); fig.savefig(OUT / "fig_core.png", dpi=130)


if __name__ == "__main__":
    import sys
    if "extras" in sys.argv:
        extras()
    else:
        main()
