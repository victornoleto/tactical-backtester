"""Leveraged Blend 4 over the long history (1987 →) with testfol.io series: defense, unified version and sector.

    uv run python -m scripts.blend4.optimize_blend4_long
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from tbt.ohlc import load_panels
from scripts.blend4 import optimize_blend4 as m
from scripts.blend4 import optimize_blend4_unified as u
from scripts.data.testfolio import series

warnings.filterwarnings("ignore")
OUT = u.OUT
SIM = {"GLD": "GLDSIM", "UUP": "UUPSIM", "ZROZ": "ZROZSIM", "TMF": "TMFSIM", "KMLM": "KMLMSIM", "TECL": "TECLSIM",
       "SOXL": "SOXLSIM", "ROM": "XLKSIM?L=2"}
REAL = ["GLD", "UUP", "ZROZ", "TMF", "TECL", "SOXL", "ROM", "USD", "TLT"]
PER = {"1987–99": ("1987-01-01", "1999-12-31"), "2000–10": ("2000-01-01", "2010-12-31"),
       "2011–18": ("2011-02-23", "2018-12-31"), "2019–26": ("2019-01-02", None)}


def prep():
    ds, dl = m.data(False), m.data(True)
    C, O, _ = load_panels(set(REAL))
    for t in REAL:
        if t not in ds.C:
            ds.C[t], ds.O[t] = C[t].reindex(ds.C.index), O[t].reindex(ds.O.index)
    k = series("KMLMSIM").reindex(ds.C.index)
    ds.C["KMLM"], ds.O["KMLM"] = k, k.shift(1)
    for t, s in SIM.items():                      # long panel: close only; the order executes at the signal's close
        if t not in dl.C:
            x = series(s).reindex(dl.C.index)
            dl.C[t], dl.O[t] = x, x.shift(1)
    for d in (ds, dl):
        d.ret = d.C.pct_change().fillna(0.0)
    return ds, dl


def swap(a: str, b: str, f: float = 1.0):
    """Leveraged version with the fraction f of ETF `a` swapped for `b`."""
    return lambda dt, v: m.remap(m.ref_w(dt, "l"), {a: {b: f, a: 1 - f} if f < 1 else {b: 1.0}})


def defs():
    b = u.bld
    D = {"reference (SHY + BIL)": lambda dt, v: m.ref_w(dt, v)}
    for a in ("BIL", "IEF", "TLT", "ZROZ", "TMF", "GLD", "UUP", "KMLM"):
        D[f"fixed defense: {a}"] = b(lambda dt, a=a: u.s_static(dt, {a: 1.0}))
    D["fixed defense: 50% BIL + 25% IEF + 25% GLD"] = b(lambda dt: u.s_static(dt, {"BIL": .5, "IEF": .25, "GLD": .25}))
    for a in ("IEF", "TLT", "GLD"):
        D[f"{a} if above SMA200, else BIL"] = b(lambda dt, a=a: u.s_trend(dt, a, 200))
    D["highest 126 d return among BIL/IEF/TLT/GLD/UUP"] = b(lambda dt: u.s_mom(dt, ["BIL", "IEF", "TLT", "GLD", "UUP"], 126))
    D["unified (4 ETFs)"] = u.net
    return D


def sector():
    return {"reference (QLD + TQQQ)": lambda dt, v: m.ref_w(dt, "l"),
            "TQQQ → TECL (3x technology)": swap("TQQQ", "TECL"), "TQQQ → SOXL (3x semiconductors)": swap("TQQQ", "SOXL"),
            "QLD → ROM (2x technology)": swap("QLD", "ROM"),
            "QLD → ROM and TQQQ → TECL": lambda dt, v: m.remap(m.ref_w(dt, "l"), {"QLD": {"ROM": 1.0}, "TQQQ": {"TECL": 1.0}}),
            "QLD → USD (2x semiconductors)": swap("QLD", "USD"),
            "half of QLD in ROM": swap("QLD", "ROM", 0.5)}


def table(builds: dict, v: str, long_only=()) -> pd.DataFrame:
    ds, dl = m.data(False), m.data(True)
    rows = []
    for name, b in builds.items():
        row = {"config": name}
        try:
            W = b(dl, v)
            W = W.loc[:, (W != 0).any()]
            first = dl.C[W.columns].notna().all(axis=1).idxmax()
            for p, (a, z) in {**PER, "1987–2026": ("1987-01-13", None)}.items():
                if pd.Timestamp(a) < first:
                    continue
                s = m._st(W, dl, max(pd.Timestamp(a), dl.start), z)
                row.update({f"{p} ret": s["cagr_ir"], f"{p} sh": s["sh_ir"], f"{p} dd": s["dd_ir"]})
        except KeyError:
            pass
        try:                                                     # 2011 → with real ETFs and real open
            s = m._st(b(ds, v), ds, m.START, None)
            row.update({"real ret": s["cagr_ir"], "real sh": s["sh_ir"], "real dd": s["dd_ir"], "_eq": s["_net"]})
        except KeyError:
            pass
        rows.append(row)
    return pd.DataFrame(rows).set_index("config")


def drawdowns() -> pd.DataFrame:
    """Every drawdown of 15% or more of the S&P 500 since 1962 and what each defense returned from peak to trough."""
    names = {"S&P 500": "SPYSIM", "cash": "CASHX", "SHY": "SHYSIM", "IEF": "IEFSIM", "TLT": "TLTSIM", "gold": "GLDSIM",
             "dollar": "UUPSIM"}
    P = pd.DataFrame({k: series(s) for k, s in names.items()}).loc["1962":]
    spy = P["S&P 500"]
    dd = spy / spy.cummax() - 1
    rows, i = [], 0
    peaks = spy.index[spy == spy.cummax()]
    for a, b in zip(peaks[:-1], peaks[1:]):
        seg = dd.loc[a:b]
        if seg.min() <= -0.15:
            t = seg.idxmin()
            w = P.loc[a:t]
            rows.append({"peak": a.date(), "trough": t.date(), **(w.iloc[-1] / w.iloc[0] - 1).to_dict()})
    seg = dd.loc[peaks[-1]:]
    return pd.DataFrame(rows)


def fig(T: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    a, b = T.loc["reference (SHY + BIL)", "_eq"], T.loc["unified (4 ETFs)", "_eq"]
    f, ax = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    for s, st, lw, lab in ((a, "-", 2.6, "original (6 ETFs)"), (b, "--", 1.3, "unified (4 ETFs)")):
        ax[0].plot(s / s.iloc[0], st, lw=lw, color="black" if st == "--" else "0.6", label=lab)
        ax[1].plot(s / s.cummax() - 1, st, lw=lw, color="black" if st == "--" else "0.6")
    ax[0].set_yscale("log"); ax[0].legend(frameon=False); ax[0].set_title("Leveraged Blend 4: original (thick light line) × unified (dark dashed), after tax")
    ax[0].set_ylabel("equity (1 = start)"); ax[1].set_ylabel("drawdown from peak")
    for x in ax:
        x.grid(alpha=.3)
    f.tight_layout(); f.savefig(OUT / "fig_unified.png", dpi=130)


def main():
    ds, dl = prep()
    pd.set_option("display.width", 330, "display.max_columns", 60)
    q = drawdowns(); q.to_csv(OUT / "market_drawdowns.csv", index=False)
    print("== S&P drawdowns ≥ 15% since 1962 ==\n", q.round(3).to_string(index=False))
    r = pd.DataFrame({"SPY": series("SPYSIM"), "TLT": series("TLTSIM"), "GLD": series("GLDSIM")}).pct_change()
    c = pd.DataFrame({"corr SPY×TLT": r["SPY"].rolling(252).corr(r["TLT"]), "corr SPY×gold": r["SPY"].rolling(252).corr(r["GLD"])})
    dec = c.groupby((c.index.year // 10) * 10).mean().round(2); dec.to_csv(OUT / "correlation_by_decade.csv")
    print("\n== mean daily correlation by decade ==\n", dec.to_string())

    T = table(defs(), "l"); fig(T)
    eqs = T.pop("_eq")
    T.to_csv(OUT / "long_defense.csv")
    print("\n== defense and unified, leveraged, after tax ==\n", T.round(3).to_string())
    yr = pd.DataFrame({k: eqs[k].resample("YE").last().pct_change() for k in ("reference (SHY + BIL)", "unified (4 ETFs)")})
    yr.index = yr.index.year; yr.to_csv(OUT / "unified_by_year.csv")
    print("\n== by year ==\n", yr.round(3).T.to_string())
    Wr, Wu = m.ref_w(ds, "l").loc[m.START:], u.net(ds, "l").loc[m.START:]
    print("\nmean weight original:", Wr.mean().round(3).to_dict(), "\nmean weight unified:", Wu.mean().round(3).to_dict())
    print("days with TQQQ: original", float((Wr["TQQQ"] > 0).mean().round(3)), "unified", float((Wu["TQQQ"] > 0).mean().round(3)))
    print("days with PSQ: original", float((Wr["PSQ"] > 0).mean().round(3)), "unified", float((Wu["PSQ"] > 0).mean().round(3)))

    S = table(sector(), "l"); S.pop("_eq"); S.to_csv(OUT / "long_sector.csv")
    print("\n== sector, leveraged, after tax ==\n", S.round(3).to_string())
    rows = [m.trial("sector", "sector", k, 0, b, "l", long_ok=False) for k, b in list(sector().items())[1:]]
    st = pd.DataFrame([{k: x for k, x in r.items() if not k.startswith("_")} for r in rows])
    st.to_csv(OUT / "trials_sector.csv", index=False)
    print(st[["config", "cagr_ir", "sh_ir", "dd_ir", "dsh", "ddd", "is_dsh", "oos_dsh", "oos_ddd", "q_covid", "q_bear22",
              "q_tarifas25", "bs_p_accept"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
