"""M4UX: unified, leveraged Blend 4, TQQQ only, with defense in ZROZ (if above SMA200) or BIL.

    every day, after the close:
      run the 4 Blend 4 rules, 25% each
      B = 2 × (weight in QQQ + SPY) + 3 × (weight in QLD) − (weight in PSQ)
      if B ≥ 0:  TQQQ = B / 3
      else:      PSQ = −B
      defense = the rest, in ZROZ if ZROZ > SMA200(ZROZ), else in BIL
      order at the next open only if some asset changed by more than 5 p.p.

Also builds the long panel (1988 →) with GDE and RSST for the core test.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from scripts.blend4 import optimize_blend4 as m
from scripts.blend4 import optimize_blend4_long as lg
from scripts.blend4 import optimize_blend4_unified as u
from scripts.data.testfolio import DIR, series

SMA = 200
START = "1988-01-04"           # KMLMSIM (RSST trend leg before 2000) starts on 12/31/1987


def weights(dt, defense: str = "ZROZ", sma: int = SMA, tqqq_only: bool = True) -> pd.DataFrame:
    """tqqq_only=False returns the previous version (QLD up to 2x and TQQQ only on what exceeds 2x)."""
    W = u.net(dt, "l")
    if tqqq_only:                                         # same exposure: QLD w becomes TQQQ 2w/3, and w/3 goes to the defense
        W = W.assign(TQQQ=W["TQQQ"] + W["QLD"] * 2 / 3, BIL=W["BIL"] + W["QLD"] / 3).drop(columns="QLD")
    return u.with_def(W, u.s_trend(dt, defense, sma)) if defense else W


def rsst_v2() -> tuple[pd.Series, dict]:
    """RSSTSIM from 2000 onwards; before that, SPYSIM + KMLMSIM − CASHX − fee (fee calibrated over 2000–2026)."""
    P = pd.DataFrame({k: series(k) for k in ("SPYSIM", "KMLMSIM", "CASHX", "RSSTSIM")})
    R = P.pct_change()
    raw = R["SPYSIM"] + R["KMLMSIM"] - R["CASHX"]
    j = pd.concat([raw, R["RSSTSIM"]], axis=1, keys=["m", "r"]).dropna()
    lo, hi = -0.10, 0.10
    for _ in range(60):                                   # fee that equalizes the compounded return over the common stretch
        f = (lo + hi) / 2
        if np.log1p(j.m - f / 252).sum() > np.log1p(j.r).sum():
            lo = f
        else:
            hi = f
    mod = raw - f / 252
    r = R["RSSTSIM"].where(R["RSSTSIM"].notna(), mod).loc["1988":]
    v2 = (1 + r.fillna(0.0)).cumprod() * 10000
    jm = pd.concat([mod, R["RSSTSIM"]], axis=1, keys=["m", "r"]).dropna()
    ann = lambda x: (1 + x).prod() ** (252 / len(x)) - 1  # noqa: E731
    info = {"calibrated rate p.a.": f, "daily correlation": float(jm.m.corr(jm.r)),
            "monthly correlation": float((1 + jm).resample("ME").prod().corr().iloc[0, 1]),
            "tracking error p.a.": float((jm.m - jm.r).std() * np.sqrt(252)),
            **{f"{a}–{b} model/RSSTSIM": (float(ann(jm.m.loc[a:b])), float(ann(jm.r.loc[a:b])))
               for a, b in (("2000", "2009"), ("2010", "2019"), ("2020", "2026"))}}
    v2.to_csv(DIR / "RSST_v2.csv", header=["RSST_v2"], index_label="date")
    return v2, info


@lru_cache(maxsize=None)
def panel():
    """Long panel with the M4UX ETFs, GDE (GDESIM) and RSST (v2). Simulated series: close only."""
    _, dl = lg.prep()
    v2, info = rsst_v2()
    for t, s in (("GDE", series("GDESIM")), ("RSST", v2)):
        x = s.reindex(dl.C.index)
        dl.C[t], dl.O[t] = x, x.shift(1)
    dl.ret = dl.C.pct_change().fillna(0.0)
    return dl, info


if __name__ == "__main__":
    dl, info = panel()
    for k, v in info.items():
        print(k, np.round(v, 4))
    ds = m.data(False)
    rows = {}
    for name, f in (("M4X", lambda dt: m.ref_w(dt, "l")), ("unified with BIL", lambda dt: weights(dt, "", tqqq_only=False)),
                    ("unified ZROZ/BIL", lambda dt: weights(dt, tqqq_only=False)), ("M4UX (TQQQ only)", weights)):
        r = {}
        for p, (a, z) in {**lg.PER, "1987–2026": ("1987-01-13", None)}.items():
            s = m._st(f(dl), dl, max(pd.Timestamp(a), dl.start), z)
            r[p + " ret"], r[p + " sh"], r[p + " dd"] = s["cagr_ir"], s["sh_ir"], s["dd_ir"]
        s = m._st(f(ds), ds, m.START, None)
        r["real ret"], r["real sh"], r["real dd"], r["real turns/year"] = s["cagr_ir"], s["sh_ir"], s["dd_ir"], s["turns"]
        rows[name] = r
    T = pd.DataFrame(rows)
    T.to_csv(u.OUT / "m4ux_final.csv")
    print(T.round(3).to_string())
