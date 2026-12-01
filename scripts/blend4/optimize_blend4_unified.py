"""Unified Blend 4: standardize the defense, replace the defense with a regime trigger and consolidate the exposure.

Reuses the protocol of scripts/blend4/optimize_blend4.py (IS 2011–18 / OOS 2019–26, paired bootstrap, pre-2011,
materiality of 0.02 Sharpe or 1 p.p. of drawdown). Only writes to output/blend4/optimization/unified/.

    uv run python -m scripts.blend4.optimize_blend4_unified
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from tbt import robust as rb
from tbt.ohlc import load_panels
from scripts.blend4 import optimize_blend4 as m

warnings.filterwarnings("ignore")
OUT = m.OUT / "unified"
EXTRA = ["TLT", "GLD", "UUP"]
DEF = ["SHY", "BIL"]


def prep():
    """Adds to the short panel the defense assets that the original Blend 4 does not use."""
    dt = m.data(False)
    if "GLD" not in dt.C:
        C, O, _ = load_panels(set(EXTRA))
        for t in EXTRA:
            if t not in dt.C:
                dt.C[t], dt.O[t] = C[t].reindex(dt.C.index), O[t].reindex(dt.O.index)
        dt.ret = dt.C.pct_change().fillna(0.0)
    return dt


# ---------------------------------------------------------------- defense selectors (rows sum to 1)
def onehot(pick: pd.Series, cols) -> pd.DataFrame:
    return pd.DataFrame({c: (pick == c).astype(float) for c in cols}, index=pick.index)


def s_static(dt, mixw: dict) -> pd.DataFrame:
    return pd.DataFrame({k: pd.Series(x, index=dt.C.index) for k, x in mixw.items()})


def s_trend(dt, a: str, L: int) -> pd.DataFrame:
    """`a` while its price is above its own L-day average; else BIL."""
    up = dt.C[a] > dt.C[a].rolling(L).mean()
    return onehot(pd.Series(np.where(up, a, "BIL"), index=dt.C.index), [a, "BIL"])


def s_corr(dt, a: str, L: int) -> pd.DataFrame:
    """`a` while the L-day correlation between SPY and TLT is negative (bonds protect equities); else BIL."""
    r = dt.C[["SPY", "TLT"]].pct_change()
    neg = r["SPY"].rolling(L).corr(r["TLT"]) < 0
    return onehot(pd.Series(np.where(neg, a, "BIL"), index=dt.C.index), [a, "BIL"])


def s_mom(dt, cands: list[str], L: int) -> pd.DataFrame:
    """The one with the highest L-day return among the candidates (BIL is in the list: it is the absolute filter)."""
    mom = dt.C[cands].pct_change(L)
    ok = mom.notna().all(axis=1)
    pick = mom.fillna(-9.0).idxmax(axis=1).where(ok, "BIL")
    return onehot(pick, cands)


def with_def(W: pd.DataFrame, S: pd.DataFrame) -> pd.DataFrame:
    """Replaces all of the defense weight (SHY + BIL) with the selector S."""
    d = W[[c for c in DEF if c in W]].sum(axis=1)
    out = W.drop(columns=[c for c in DEF if c in W])
    for c in S:
        out[c] = out.get(c, 0.0) + S[c].reindex(W.index).fillna(0.0) * d
    return out.fillna(0.0)


# ---------------------------------------------------------------- consolidated exposure
def net(dt, v: str) -> pd.DataFrame:
    """Sums the Nasdaq exposure of the 4 rules (PSQ offsets QQQ) and builds it with the fewest ETFs.
    The remainder goes to BIL."""
    W = m.mix(dt)
    g = lambda c: W[c] if c in W else 0.0
    if v == "u":
        B = g("QQQ") + g("SPY") + 2 * g("QLD") - g("PSQ")
        hi, lo, k = "QLD", "QQQ", 1.0
    else:
        B = 2 * g("QQQ") + 2 * g("SPY") + 3 * g("QLD") - g("PSQ")
        hi, lo, k = "TQQQ", "QLD", 2.0
    out = pd.DataFrame(0.0, index=W.index, columns=[hi, lo, "PSQ", "BIL"])
    up = B > k
    out[hi] = np.where(up, B - k, 0.0)                       # upper step only on the part above k
    out[lo] = np.where(up, (k + 1) - B, np.clip(B, 0, None) / k)
    out["PSQ"] = np.clip(-B, 0, None)
    out["BIL"] = 1 - out[[hi, lo, "PSQ"]].sum(axis=1)
    return out


def bld(sel):
    return lambda dt, v: m.lever(with_def(m.mix(dt), sel(dt)), v)


def configs():
    c = []
    for a in ("BIL", "SHY", "IEF", "TLT", "GLD"):
        c.append(("static", f"fixed defense: {a}", a, bld(lambda dt, a=a: s_static(dt, {a: 1.0}))))
    c.append(("static", "fixed defense: 50% BIL + 25% IEF + 25% GLD", "mix",
              bld(lambda dt: s_static(dt, {"BIL": .5, "IEF": .25, "GLD": .25}))))
    for a in ("IEF", "TLT"):
        for L in (167, 200, 240):
            c.append((f"trend_{a}", f"{a} if above SMA{L}, else BIL", L, bld(lambda dt, a=a, L=L: s_trend(dt, a, L))))
    for L in (50, 60, 72):
        c.append(("corr_IEF", f"IEF if corr{L}(SPY,TLT) < 0, else BIL", L, bld(lambda dt, L=L: s_corr(dt, "IEF", L))))
    for name, cands in (("mom3", ["BIL", "IEF", "GLD"]), ("mom5", ["BIL", "IEF", "TLT", "GLD", "UUP"])):
        for L in (50, 60, 72, 105, 126, 151):
            fam = f"{name}_{'short' if L < 100 else 'long'}"
            c.append((fam, f"highest {L} d return among {'/'.join(cands)}", L,
                      bld(lambda dt, cands=cands, L=L: s_mom(dt, cands, L))))
    c.append(("consolidated", "consolidated exposure (PSQ offsets QQQ; remainder in BIL)", 0, net))
    return c


PARAM = ["trend_IEF", "trend_TLT", "corr_IEF", "mom3_short", "mom3_long", "mom5_short", "mom5_long"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    prep()
    rows = [m.trial("unif", fam, lab, p, b, v) for v in ("u", "l") for fam, lab, p, b in configs()]
    full = pd.DataFrame([{k: x for k, x in r.items() if not k.startswith("_")} for r in rows])
    full.to_csv(OUT / "trials.csv", index=False)
    R = pd.DataFrame({f"{r['config']}|{r['version']}": r["_r"] for r in rows})
    R.to_pickle(OUT / "ret.pkl")

    out = []
    for v in ("u", "l"):
        for fam in dict.fromkeys(r["family"] for r in rows):
            fr = [r for r in rows if r["family"] == fam and r["version"] == v]
            if fam in PARAM:
                c, ng = m.pick(rows, fam, v)
                out.append({**c, **m.walk_forward(fr, v), "neighbors_ok": f"{sum(n['ok'] for n in ng)}/{len(ng)}",
                            "verdict": m.verdict(c, ng)})
            else:
                out += [{**c, "neighbors_ok": "n/a", "verdict": m.verdict(c)} for c in fr]
    cand = pd.DataFrame([{k: x for k, x in r.items() if not k.startswith("_")} for r in out])

    # DSR of the gain: 194 trials from the previous round + this one's
    n = 194 + len(rows)
    rf = m.data(False).rf
    for v in ("u", "l"):
        ref = m.ref(v)["_r"]
        Dm = R[[c for c in R if c.endswith(f"|{v}")]].sub(ref, axis=0)
        ds = (Dm.mean() / Dm.std() * np.sqrt(252)).replace([np.inf, -np.inf], np.nan).dropna()
        for i in cand.index[cand.version == v]:
            d = Dm[f"{cand.at[i, 'config']}|{v}"].dropna()
            if d.std() > 1e-9:
                cand.at[i, "dsr_gain"] = rb.deflated_sharpe(d, n_trials=n, trial_sharpes_annual=ds.to_numpy())["DSR"]
    cand.to_csv(OUT / "candidates.csv", index=False)

    pd.set_option("display.width", 320, "display.max_rows", 200)
    cols = ["version", "config", "cagr_ir", "sh_ir", "dd_ir", "turnover", "dsh", "ddd", "is_dsh", "oos_dsh", "oos_ddd",
            "pre_dsh", "q_covid", "q_bear22", "q_tarifas25", "bs_p_accept", "wf_dsh", "neighbors_ok", "dsr_gain",
            "verdict"]
    for v in ("u", "l"):
        r = m.ref(v)
        print(f"\nREF {v}: cagr_ir {r['cagr_ir']:.3f} sh_ir {r['sh_ir']:.3f} dd_ir {r['dd_ir']:.3f} "
              f"covid {r['q_covid']:.3f} bear22 {r['q_bear22']:.3f} tarifas25 {r['q_tarifas25']:.3f}")
    print("\n== all ==")
    print(full[[c for c in cols if c in full]].round(3).to_string(index=False))
    print("\n== candidates ==")
    print(cand[[c for c in cols if c in cand]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
