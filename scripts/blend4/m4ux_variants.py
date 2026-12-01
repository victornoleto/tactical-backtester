"""M4UX simplifications: QLD only, TQQQ only, and the inverse ETF at −1x, −2x or −3x. After tax, 1988–2026 and 2011–2026.

    uv run python -m scripts.blend4.m4ux_variants
"""
import warnings

import numpy as np
import pandas as pd

from tbt.ohlc import load_panels
from scripts.blend4 import m4ux
from scripts.blend4 import optimize_blend4 as m
from scripts.blend4 import optimize_blend4_long as lg
from scripts.blend4 import optimize_blend4_unified as u

warnings.filterwarnings("ignore")
OUT = u.OUT
INV = {"PSQ": 1, "QID": 2, "SQQQ": 3}


def prep():
    ds, dl = lg.prep()
    C, O, _ = load_panels({"QID", "SQQQ"})
    for t in ("QID", "SQQQ"):
        if t not in ds.C:
            ds.C[t], ds.O[t] = C[t].reindex(ds.C.index), O[t].reindex(ds.O.index)
    if "QID" not in dl.C:                                   # before 2006: −2 × QQQ + 3 × interest − calibrated drag
        rq, real = dl.C["QQQ"].pct_change(), C["QID"].reindex(dl.C.index).pct_change()
        model = -2 * rq + 3 * dl.rf
        k = float((model - real)[real.notna()].mean())
        r = real.where(real.notna(), model - k).fillna(0.0)
        idx = (1 + r).cumprod()
        cr = C["QID"].reindex(dl.C.index)
        d0 = cr.first_valid_index()
        dl.C["QID"] = idx * (cr[d0] / idx[d0])               # same scale as the real price, to match the real open
        gap = dl.O["QQQ"] / dl.C["QQQ"].shift(1) - 1
        o = O["QID"].reindex(dl.C.index)
        dl.O["QID"] = o.where(o.notna(), dl.C["QID"].shift(1) * (1 - 2 * gap))
    for d in (ds, dl):
        d.ret = d.C.pct_change().fillna(0.0)
    return ds, dl


def weights(dt, up: str = "both", inv: str = "PSQ", k: float = 1.0, no_inv: bool = False) -> pd.DataFrame:
    """up: both | qld | tqqq. inv: ETF that carries the negative exposure. k: strength of rule 4's hedge
    (1 = PSQ as in the original; 2 and 3 = the same weight in QID or SQQQ)."""
    W = m.mix(dt)
    g = lambda c: W[c] if c in W else 0.0               # noqa: E731
    B = 2 * g("QQQ") + 2 * g("SPY") + 3 * g("QLD") - k * g("PSQ")
    out = pd.DataFrame(0.0, index=W.index, columns=["TQQQ", "QLD", inv, "BIL"])
    pos = np.clip(B, 0, None)
    if up == "both":
        out["TQQQ"] = np.clip(pos - 2, 0, None)
        out["QLD"] = np.where(pos > 2, 3 - pos, pos / 2)
    elif up == "qld":
        out["QLD"] = np.clip(pos, 0, 2) / 2             # cap at 2x: what would exceed 2 is left out
    else:
        out["TQQQ"] = pos / 3
    out[inv] = 0.0 if no_inv else np.clip(-B, 0, None) / INV[inv]
    out["BIL"] = 1 - out[["TQQQ", "QLD", inv]].sum(axis=1)
    out = out.loc[:, (out != 0).any()]
    return u.with_def(out, u.s_trend(dt, "ZROZ", m4ux.SMA))


VAR = {"M4UX (QLD + TQQQ, PSQ)": {},
       "QLD only (2x cap)": dict(up="qld"),
       "TQQQ only (B / 3)": dict(up="tqqq"),
       "inverse in QID, same exposure": dict(inv="QID"),
       "inverse in SQQQ, same exposure": dict(inv="SQQQ"),
       "2x hedge (QID at PSQ's weight)": dict(inv="QID", k=2),
       "3x hedge (SQQQ at PSQ's weight)": dict(inv="SQQQ", k=3),
       "no hedge (PSQ becomes cash)": dict(k=0),
       "TQQQ only + 3x hedge in SQQQ": dict(up="tqqq", inv="SQQQ", k=3),
       "TQQQ only, net short becomes cash (no PSQ)": dict(up="tqqq", no_inv=True)}


def main():
    ds, dl = prep()
    rows, ref = {}, None
    for name, kw in VAR.items():
        r = {}
        Wl, Ws = weights(dl, **kw), weights(ds, **kw)
        for p, (a, z) in {"1988–99": ("1988-01-04", "1999-12-31"), "2000–10": ("2000-01-01", "2010-12-31"), "1988–2026": ("1988-01-04", None)}.items():
            s = m._st(Wl, dl, a, z)
            r[p + " ret"], r[p + " sh"], r[p + " dd"] = s["cagr_ir"], s["sh_ir"], s["dd_ir"]
        s = m._st(Ws, ds, m.START, None)
        r.update({"real ret": s["cagr_ir"], "real sh": s["sh_ir"], "real dd": s["dd_ir"], "real ret pre-tax": s["cagr"], "turns/year": s["turns"]})
        eq = s["_net"]
        for lab, (a, z) in m.CRASH.items():
            e = eq.loc[a:z]
            r["q " + lab] = e.iloc[-1] / e.iloc[0] - 1
        rr = eq.pct_change().iloc[1:]
        if ref is None:
            ref = rr
        else:
            b = m.bootstrap(rr, ref, ds.rf)
            r.update({"bs sharpe": b["bs_p_sh"], "bs drawdown": b["bs_p_dd"], "bs accept": b["bs_p_accept"]})
        w = Ws.loc[m.START:]
        r["mean weight"] = ", ".join(f"{c} {v:.0%}" for c, v in w.mean().items() if v > 0.003)
        r["mean exposure"] = float((2 * w.get("QLD", 0) + 3 * w.get("TQQQ", 0) - sum(INV[i] * w.get(i, 0) for i in INV)).mean())
        rows[name] = r
    T = pd.DataFrame(rows).T
    T.to_csv(OUT / "m4ux_variants.csv")
    pd.set_option("display.width", 330, "display.max_columns", 40, "display.max_colwidth", 60)
    print(T.drop(columns=["mean weight"]).astype(float).round(3).to_string())
    print(T["mean weight"].to_string())


if __name__ == "__main__":
    main()
