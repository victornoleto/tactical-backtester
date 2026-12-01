"""Blend 4 optimization with an anti-overfitting protocol (library + hypotheses 1 to 6).

    uv run python -m scripts.blend4.optimize_blend4 ref          # checks the reference
    uv run python -m scripts.blend4.optimize_blend4 h1 ... h6    # one hypothesis at a time (writes trials_hN.csv)
    uv run python -m scripts.blend4.optimize_blend4 all

Everything is written to output/blend4/optimization/. Nothing in tbt/ is changed.

Conventions:
  - version "u" = Blend 4; "l" = leveraged Blend 4 (QQQ→QLD, QLD→TQQQ, SPY→SSO);
  - manual execution (signal at the close, order at the next open), 5 bps, 15% annual tax;
  - "sh" = Sharpe in excess of the T-bill; "_ir" = after-tax curve; "cagr_ir" liquidates at the end;
  - in sample (IS) = 02/23/2011 to 12/31/2018; out of sample (OOS) = 01/02/2019 onwards;
  - "pre-2011" = simulated long history (scripts.portfolio.telltale.long_panels), 1988 to 02/22/2011.
"""
from __future__ import annotations

import json
import sys
import warnings
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from tbt import robust as rb
from tbt.composer import Symphony
from tbt.ohlc import load_panels, risk_free
from tbt.sim import simulate

warnings.filterwarnings("ignore")

OUT = Path("output/blend4/optimization")
D = Path("data/composer")
RULES = {"r1": "LLhJx8LRrg0HkU7B70ce", "r2": "2cuimtTihBBpJgf7FSis", "r3": "Jz4pndF9A7Ytw28L6N5M",
         "r4": "XcqkOgXtgLUVKnCtzmMi", "ac": "U4MDrI1Gf5YZWOmcDWB2"}
NAMES = {"r1": "Simple S&P 500", "r2": "Pop Bot", "r3": "Beat The Market V2", "r4": "QLD FTLT", "ac": "Anti-chop QLD FTLT"}
M4 = ("r1", "r2", "r3", "r4")
LEV = {"QQQ": "QLD", "QLD": "TQQQ", "SPY": "SSO"}
RISK = ["QQQ", "QLD", "TQQQ", "SPY", "SSO", "PSQ"]
START, IS_END, OOS_START = "2011-02-23", "2018-12-31", "2019-01-02"
CRASH = {"covid": ("2020-02-19", "2020-03-23"), "bear22": ("2021-11-19", "2022-12-28"),
         "tarifas25": ("2025-02-19", "2025-04-08")}
TD = 252
G = 1.2          # grid ratio: each point's neighbor is at ±20%


# ---------------------------------------------------------------- data
@lru_cache(maxsize=None)
def data(long: bool = False) -> SimpleNamespace:
    """Panels + weights of each rule (computed on the full history, original assets)."""
    syms = {k: Symphony(json.load(open(D / f"{i}_symphony.json", encoding="utf-8"))) for k, i in RULES.items()}
    tick = set().union(*[s.tickers() for s in syms.values()]) | set(LEV.values()) | {"QQQ", "SPY", "BIL", "SHY", "IEF"}
    if long:
        from scripts.portfolio.telltale import long_panels

        C, O, rf, _ = long_panels("opt")
        C, O = C.copy(), O.copy()
    else:
        C, O, _ = load_panels(tick | {"SGOV"})
        C, O = C.copy(), O.copy()
        rf = risk_free(C.index)
        # SGOV only exists since 2020: before that BIL stands in (same economic asset, T-bills)
        r = C["SGOV"].pct_change().where(C["SGOV"].pct_change().notna(), C["BIL"].pct_change())
        ok = C["BIL"].notna()
        C["SGOVx"] = (1 + r.where(ok).fillna(0.0)).cumprod().where(ok) * 100
        O["SGOVx"] = C["SGOVx"].shift(1)
    RW = {}
    for k, s in syms.items():
        tk = sorted(s.tickers())
        first = C[tk].notna().all(axis=1).idxmax()
        RW[k] = s.weights(C[tk].loc[first:] if long else C[tk]).reindex(C.index).fillna(0.0)
    first = C[sorted(tick & set(C.columns))].notna().all(axis=1).idxmax()
    ret = C.pct_change().fillna(0.0)
    return SimpleNamespace(C=C, O=O, rf=rf.reindex(C.index).fillna(0.0), RW=RW, long=long, first=first, ret=ret,
                           start=C.index[C.index.get_loc(first) + 260])


def lev_map(lam: float = 1.0, tickers=("QQQ", "QLD", "SPY")) -> dict:
    """{ticker: {ticker traded: fraction}}: moves up one leverage step on `lam` of the weight."""
    return {t: ({LEV[t]: lam, t: 1 - lam} if lam < 1 else {LEV[t]: 1.0}) for t in tickers}


def remap(W: pd.DataFrame, m: dict) -> pd.DataFrame:
    new: dict = {}
    for c in W.columns:
        for t, f in m.get(c, {c: 1.0}).items():
            if f:
                new[t] = new[t] + W[c] * f if t in new else W[c] * f
    return pd.DataFrame(new)


def mix(dt, rw: dict | None = None) -> pd.DataFrame:
    """Sum of the rules with weights `rw` ({rule: scalar or daily series}); default: the 4 at equal weight."""
    rw = rw or {k: 0.25 for k in M4}
    out = None
    for k, w in rw.items():
        x = dt.RW[k].mul(w, axis=0) if isinstance(w, pd.Series) else dt.RW[k] * w
        out = x if out is None else out.add(x, fill_value=0.0)
    return out.fillna(0.0)


def lever(W: pd.DataFrame, v: str) -> pd.DataFrame:
    return remap(W, lev_map()) if v == "l" else W


def ref_w(dt, v: str) -> pd.DataFrame:
    return lever(mix(dt), v)


def c2c(dt, W: pd.DataFrame) -> pd.Series:
    """Daily close-to-close return of yesterday's target (only to estimate risk; no cost or tax)."""
    return (W.shift(1) * dt.ret[W.columns]).sum(axis=1)


# ---------------------------------------------------------------- evaluation
def _st(W, dt, start, end, **kw) -> dict:
    kw = {"exec": "next_open", **kw}
    s = simulate(W, dt.O, dt.C, start=start, end=end, **kw)
    g, n = s.stats("gross", dt.rf), s.stats("net", dt.rf)
    return {"cagr": g["cagr"], "sh": g["sharpe_rf"], "dd": g["max_dd"], "cagr_ir": n["cagr_liq"],
            "sh_ir": n["sharpe_rf"], "dd_ir": n["max_dd"], "turnover": g["turnover_yr"], "turns": g["rotations_yr"],
            "_net": s.net.equity, "_gross": s.gross.equity}


def evaluate(build, v: str, long_ok: bool = True, **simkw) -> dict:
    """build(dt, v) -> W. Measures over the full period, IS, OOS, drawdowns and (if possible) the long history."""
    dt = data(False)
    W = build(dt, v)
    out = {}
    full = _st(W, dt, START, None, **simkw)
    for lab, (a, b) in (("is", (START, IS_END)), ("oos", (OOS_START, None))):
        s = _st(W, dt, a, b, **simkw)
        out.update({f"{lab}_{k}": x for k, x in s.items() if not k.startswith("_")})
    eq = full.pop("_net")
    gq = full.pop("_gross")
    out = {**full, **out}
    for lab, (a, b) in CRASH.items():
        s = eq.loc[a:b]
        out[f"q_{lab}"] = s.iloc[-1] / s.iloc[0] - 1
    out["_r"] = eq.pct_change().iloc[1:]
    out["_eq"], out["_gq"] = eq, gq
    if long_ok:
        dl = data(True)
        try:
            Wl = build(dl, v)
            s = _st(Wl, dl, dl.start, None, **simkw)
            out.update({f"long_{k}": s[k] for k in ("cagr", "sh", "cagr_ir", "sh_ir", "dd_ir")})
            p = _st(Wl, dl, dl.start, "2011-02-22", **simkw)
            out.update({f"pre_{k}": p[k] for k in ("cagr_ir", "sh_ir", "dd_ir")})
        except KeyError:
            pass
    return out


@lru_cache(maxsize=None)
def boot_idx(n: int, paths: int = 2000, block: float = 20, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    jump = rng.random((paths, n)) < 1 / block
    jump[:, 0] = True
    starts = rng.integers(0, n, (paths, n))
    pos = np.arange(n)
    last = np.maximum.accumulate(np.where(jump, pos, 0), axis=1)
    return ((np.take_along_axis(starts, last, axis=1) + pos - last) % n).astype(np.int32)


def _paths(r: np.ndarray, rf: np.ndarray, ix: np.ndarray):
    R = r[ix]
    X = R - rf[ix]
    sh = X.mean(1) / X.std(1) * np.sqrt(TD)
    eq = np.cumprod(1 + R, axis=1)
    dd = (eq / np.maximum.accumulate(eq, axis=1) - 1).min(1)
    return sh, dd


def improves(dsh, ddd, eps_sh=0.02, eps_dd=0.01):
    """Acceptance criterion: improves the after-tax Sharpe OR the drawdown, without worsening the other by more than 0.05 / 1 p.p.
    Materiality: a gain smaller than 0.02 of Sharpe or 1 p.p. of drawdown does not count as an improvement (it is noise)."""
    return ((dsh > eps_sh) & (ddd >= -0.01)) | ((ddd > eps_dd) & (dsh >= -0.05))


def bootstrap(rc: pd.Series, rr: pd.Series, rf: pd.Series) -> dict:
    j = pd.concat([rc, rr, rf], axis=1, keys=["c", "r", "f"]).dropna()
    ix = boot_idx(len(j))
    f = j.f.to_numpy()
    sc, dc = _paths(j.c.to_numpy(), f, ix)
    sr, dr = _paths(j.r.to_numpy(), f, ix)
    return {"bs_p_sh": float((sc - sr > 0).mean()), "bs_p_dd": float((dc - dr > 0).mean()),
            "bs_p_accept": float(improves(sc - sr, dc - dr).mean()), "bs_dsh_med": float(np.median(sc - sr)),
            "bs_ddd_med": float(np.median(dc - dr))}


_REF: dict = {}


def ref(v: str) -> dict:
    if v not in _REF:
        _REF[v] = evaluate(ref_w, v)
    return _REF[v]


def trial(h: str, fam: str, label: str, param, build, v: str, long_ok=True, **simkw) -> dict:
    e = evaluate(build, v, long_ok=long_ok, **simkw)
    r = ref(v)
    row = {"hyp": h, "family": fam, "config": label, "param": param, "version": v}
    row.update({k: x for k, x in e.items() if not k.startswith("_")})
    for w in ("", "is_", "oos_"):
        row[f"{w}dsh"] = e[f"{w}sh_ir"] - r[f"{w}sh_ir"]
        row[f"{w}ddd"] = e[f"{w}dd_ir"] - r[f"{w}dd_ir"]
        row[f"{w}ok"] = bool(improves(row[f"{w}dsh"], row[f"{w}ddd"]))
    if "pre_sh_ir" in e and "pre_sh_ir" in r:
        row["pre_dsh"], row["pre_ddd"] = e["pre_sh_ir"] - r["pre_sh_ir"], e["pre_dd_ir"] - r["pre_dd_ir"]
        row["pre_ok"] = bool(improves(row["pre_dsh"], row["pre_ddd"]))
    row.update(bootstrap(e["_r"], r["_r"], data(False).rf))
    row["_r"] = e["_r"]
    return row


def walk_forward(rows: list[dict], v: str, first_test: int = 2015, step: int = 2) -> dict:
    """Anchored walk-forward on a family: every 2 years it picks the parameter with the highest after-tax Sharpe in the past
    (since 2011) and uses it in the next 2 years. Returns the Sharpe and drawdown of the stitched curve against the reference.
    (tbt/optimize.walk_forward only accepts tbt.strategy classes; here the same idea on daily returns.)"""
    rf = data(False).rf
    rr = ref(v)["_r"]
    R = pd.DataFrame({r["config"]: r["_r"] for r in rows})
    X = R.sub(rf.reindex(R.index), axis=0)
    parts, picks = [], []
    y = first_test
    while y <= R.index[-1].year:
        past = X.loc[:f"{y - 1}-12-31"]
        best = (past.mean() / past.std()).idxmax()
        picks.append(f"{y}:{best}")
        parts.append(R[best].loc[f"{y}-01-01":f"{y + step - 1}-12-31"])
        y += step
    w = pd.concat(parts)
    b = rr.reindex(w.index)

    def sh(x):
        e = x - rf.reindex(x.index)
        return float(e.mean() / e.std() * np.sqrt(TD))

    def dd(x):
        q = (1 + x).cumprod()
        return float((q / q.cummax() - 1).min())

    return {"wf_dsh": sh(w) - sh(b), "wf_ddd": dd(w) - dd(b), "wf_picks": " ".join(picks)}


def verdict(row: dict, neigh: list[dict] | None = None) -> str:
    """accepted: passes over the full period, out of sample, in ≥70% of the bootstrap and in the neighbors."""
    if not row["ok"] or not row["oos_ok"]:
        return "rejected"
    plat = all(n["ok"] for n in neigh) if neigh else True
    if row["bs_p_accept"] >= 0.70 and plat and row.get("pre_ok", True):
        return "accepted"
    return "inconclusive"


def save(rows: list[dict], h: str) -> pd.DataFrame:
    OUT.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame([{k: x for k, x in r.items() if not k.startswith("_")} for r in rows])
    df.to_csv(OUT / f"trials_{h}.csv", index=False)
    pd.DataFrame({f"{r['hyp']}|{r['config']}|{r['version']}": r["_r"] for r in rows}).to_pickle(OUT / f"ret_{h}.pkl")
    return df


COLS = ["config", "version", "cagr", "sh", "cagr_ir", "sh_ir", "dd_ir", "turnover", "dsh", "ddd", "is_dsh", "is_ddd",
        "oos_dsh", "oos_ddd", "pre_dsh", "pre_ddd", "bs_p_sh", "bs_p_dd", "bs_p_accept"]


def show(df: pd.DataFrame):
    pd.set_option("display.width", 260)
    print(df[[c for c in COLS if c in df]].round(3).to_string(index=False))


def pick(rows: list[dict], fam: str, v: str) -> tuple[dict, list[dict]]:
    """Picks in the family the parameter with the highest after-tax Sharpe IN sample; also returns the ±20% neighbors."""
    fr = [r for r in rows if r["family"] == fam and r["version"] == v]
    i = int(np.argmax([r["is_sh_ir"] for r in fr]))
    return fr[i], [fr[j] for j in (i - 1, i + 1) if 0 <= j < len(fr)]


def summarize(rows: list[dict], fams_param: list[str], h: str) -> pd.DataFrame:
    """One row per final candidate (the one chosen in the IS of each family; or each non-parametric config)."""
    out = []
    for v in ("u", "l"):
        for fam in dict.fromkeys(r["family"] for r in rows):
            if fam in fams_param:
                c, ng = pick(rows, fam, v)
                wf = walk_forward([r for r in rows if r["family"] == fam and r["version"] == v], v)
                out.append({**{k: x for k, x in c.items() if not k.startswith("_")}, **wf,
                            "neighbors_ok": f"{sum(n['ok'] for n in ng)}/{len(ng)}", "verdict": verdict(c, ng)})
            else:
                for c in (r for r in rows if r["family"] == fam and r["version"] == v):
                    out.append({**{k: x for k, x in c.items() if not k.startswith("_")}, "neighbors_ok": "n/a",
                                "verdict": verdict(c)})
    df = pd.DataFrame(out)
    df.to_csv(OUT / f"candidates_{h}.csv", index=False)
    return df


# ---------------------------------------------------------------- H1: weights between the rules
def _month_hold(w: pd.DataFrame) -> pd.DataFrame:
    """Weights computed every day but only updated on the last trading day of the month (they apply from the following
    decision day, i.e. they enter the target at the close of that last day itself: they use data up to it)."""
    last = w.groupby([w.index.year, w.index.month]).tail(1).index
    return w[w.index.isin(last)].reindex(w.index).ffill()


def rule_weights(dt, scheme: str, L: int | None = None) -> dict:
    sig = getattr(dt, "RWsig", dt.RW)          # in MOC mode, the rules' risk comes from the close weights
    R = pd.DataFrame({k: c2c(dt, sig[k]) for k in M4})
    R = R.loc[dt.first:]
    if scheme == "invvol":
        s = (R.rolling(L).std() * np.sqrt(TD)).clip(lower=0.05)        # floor of 5% p.a.: a rule in cash does not take everything
        w = 1 / s
    elif scheme == "invdd":
        eq = (1 + R).cumprod()
        if L:
            ddw = (eq / eq.rolling(L, min_periods=L // 2).max() - 1).rolling(L, min_periods=L // 2).min()
        else:
            ddw = (eq / eq.cummax() - 1).cummin()
        ddw.iloc[:TD] = np.nan                                         # wait 1 year of history
        w = 1 / ddw.abs().clip(lower=0.02)
    elif scheme == "erc":
        w = pd.DataFrame(np.nan, index=R.index, columns=R.columns)
        last = R.groupby([R.index.year, R.index.month]).tail(1).index
        X = R.to_numpy()
        for d in last:
            i = R.index.get_loc(d)
            if i + 1 < L:
                continue
            S = np.cov(X[i + 1 - L:i + 1].T) * TD
            S[np.diag_indices(4)] = np.maximum(np.diag(S), 0.05**2)
            x = np.full(4, 0.25)
            for _ in range(300):
                rc = x * (S @ x)
                x = x * np.sqrt(rc.mean() / np.maximum(rc, 1e-12))
                x /= x.sum()
            w.loc[d] = x
    w = w.div(w.sum(axis=1), axis=0)
    w = _month_hold(w).reindex(dt.C.index)
    w = w.fillna(0.25)
    return {k: w[k] for k in M4}


def h1() -> list[dict]:
    rows = []
    Ls = [int(round(63 * G**i)) for i in range(9)]                     # 63 … 271 trading days
    Ld = [int(round(504 * G**i)) for i in range(5)]                    # 2 to 4 years
    for v in ("u", "l"):
        for L in Ls:
            rows.append(trial("h1", "invvol", f"inv-vol L={L}", L,
                              lambda dt, v, L=L: lever(mix(dt, rule_weights(dt, "invvol", L)), v), v))
        for L in Ls:
            rows.append(trial("h1", "erc", f"risk parity L={L}", L,
                              lambda dt, v, L=L: lever(mix(dt, rule_weights(dt, "erc", L)), v), v))
        rows.append(trial("h1", "invdd_exp", "1/max drawdown (expanding)", 0,
                          lambda dt, v: lever(mix(dt, rule_weights(dt, "invdd", None)), v), v))
        for L in Ld:
            rows.append(trial("h1", "invdd", f"1/max drawdown L={L}", L,
                              lambda dt, v, L=L: lever(mix(dt, rule_weights(dt, "invdd", L)), v), v))
    save(rows, "h1")
    return summarize(rows, ["invvol", "erc", "invdd"], "h1")


# ---------------------------------------------------------------- H2: degree of leverage
def h2() -> list[dict]:
    rows = []
    lams = [0.0, 0.2, 0.4, 0.5, 0.6, 0.8, 1.0]
    for v in ("u", "l"):
        for lam in lams:
            rows.append(trial("h2", "lambda", f"partial remap λ={lam:.1f}", lam,
                              lambda dt, v, lam=lam: remap(mix(dt), lev_map(lam)), v))
        rows.append(trial("h2", "partial", "QQQ→QLD and SPY→SSO, QLD stays QLD", 0,
                          lambda dt, v: remap(mix(dt), lev_map(1.0, ("QQQ", "SPY"))), v))
        rows.append(trial("h2", "partial", "QQQ→QLD only", 0, lambda dt, v: remap(mix(dt), lev_map(1.0, ("QQQ",))), v))
        rows.append(trial("h2", "partial", "QLD→TQQQ only (QQQ stays QQQ)", 0,
                          lambda dt, v: remap(mix(dt), lev_map(1.0, ("QLD",))), v))
        for s in (0.5, 0.6, 0.7, 0.8, 0.9):                              # frontier: the version itself + cash
            rows.append(trial("h2", "cash", f"{s:.0%} of the strategy + {1 - s:.0%} in BIL", s,
                              lambda dt, v, s=s: scale_risk(ref_w(dt, v), pd.Series(s, index=dt.C.index)), v))
    save(rows, "h2")
    return summarize(rows, [], "h2")


# ---------------------------------------------------------------- H3: turnover and tax
def confirm(W: pd.DataFrame, k: int) -> pd.DataFrame:
    """Only adopts a new target after it repeats for k consecutive closes."""
    same = pd.Series(True, index=W.index)
    for i in range(1, k):
        same &= (W - W.shift(i)).abs().sum(axis=1) < 1e-9
    return W.where(same).ffill().fillna(W)


def h3() -> list[dict]:
    rows = []
    for v in ("u", "l"):
        for mc in (0.01, 0.05, 0.10, 0.20, 0.30, 0.55):
            rows.append(trial("h3", "min_change", f"min_change={mc:.2f}", mc, ref_w, v, min_change=mc))
        for k in (2, 3, 5):
            rows.append(trial("h3", "confirm", f"confirm the signal for {k} days", k,
                              lambda dt, v, k=k: confirm(ref_w(dt, v), k), v))
        for th in (0.05, 0.10, 0.15):
            rows.append(trial("h3", "drift_band", f"rebalance if it drifts {th:.0%} from target", th, ref_w, v,
                              rebalance="threshold", threshold=th))
        rows.append(trial("h3", "tax", "tax with loss offsetting (letter of the law)", 0, ref_w, v, carry_loss=True))
    save(rows, "h3")
    return summarize(rows, [], "h3")


# ---------------------------------------------------------------- H4: defense assets and PSQ
def defense(W: pd.DataFrame, to: str) -> pd.DataFrame:
    return remap(W, {"SHY": {to: 1.0}, "BIL": {to: 1.0}})


def psq_variant(dt, how: str) -> pd.DataFrame:
    """PSQ only appears in rule 4. cash: becomes BIL. remove: in a bull market (SPY > SMA200) stays in QQQ
    (ignores the 'stretched' signal); in a bear market becomes SHY (the other option of the same branch)."""
    r4 = dt.RW["r4"].copy()
    p = r4["PSQ"].copy()
    r4["PSQ"] = 0.0
    if how == "cash":
        r4["BIL"] = r4.get("BIL", 0.0) + p
    else:
        bull = dt.C["SPY"] > dt.C["SPY"].rolling(200).mean()
        r4["QQQ"] = r4["QQQ"] + p.where(bull, 0.0)
        r4["SHY"] = r4["SHY"] + p.where(~bull, 0.0)
    out = None
    for k in M4:
        x = (r4 if k == "r4" else dt.RW[k]) * 0.25
        out = x if out is None else out.add(x, fill_value=0.0)
    return out.fillna(0.0)


def h4() -> list[dict]:
    rows = []
    for v in ("u", "l"):
        for to in ("SHY", "BIL", "SGOVx", "IEF"):
            rows.append(trial("h4", "defense", f"defense: all in {to.replace('x', ' (BIL before 2020)')}", to,
                              lambda dt, v, to=to: lever(defense(mix(dt), to), v), v, long_ok=to != "SGOVx"))
        rows.append(trial("h4", "psq", "PSQ → cash (BIL)", 0, lambda dt, v: lever(psq_variant(dt, "cash"), v), v))
        rows.append(trial("h4", "psq", "PSQ removed (up: QQQ; down: SHY)", 0,
                          lambda dt, v: lever(psq_variant(dt, "remove"), v), v))
    save(rows, "h4")
    return summarize(rows, [], "h4")


# ---------------------------------------------------------------- H5: composition
def h5() -> list[dict]:
    rows = []
    for v in ("u", "l"):
        for k in M4:
            rw = {x: 1 / 3 for x in M4 if x != k}
            rows.append(trial("h5", "loo", f"without {NAMES[k]}", k, lambda dt, v, rw=rw: lever(mix(dt, rw), v), v))
        for k in M4:
            rw = {("ac" if x == k else x): 0.25 for x in M4}
            rows.append(trial("h5", "swap", f"Anti-chop in place of {NAMES[k]}", k,
                              lambda dt, v, rw=rw: lever(mix(dt, rw), v), v))
        rw5 = {x: 0.2 for x in M4 + ("ac",)}
        rows.append(trial("h5", "fifth", "Anti-chop as 5th rule (20% each)", 0,
                          lambda dt, v: lever(mix(dt, rw5), v), v))
        for k in M4 + ("ac",):
            rows.append(trial("h5", "alone", f"{NAMES[k]} only", k, lambda dt, v, k=k: lever(mix(dt, {k: 1.0}), v), v))
    save(rows, "h5")
    return summarize(rows, [], "h5")


# ---------------------------------------------------------------- H6: risk layer
def scale_risk(W: pd.DataFrame, s: pd.Series) -> pd.DataFrame:
    W = W.copy()
    rk = [c for c in W.columns if c in RISK]
    cut = W[rk].sum(axis=1) * (1 - s)
    W[rk] = W[rk].mul(s, axis=0)
    W["BIL"] = W.get("BIL", 0.0) + cut
    return W


def ref_sig(dt, v: str) -> pd.DataFrame:
    """Close target of the reference (in MOC mode, risk is measured on the close weights)."""
    return lever(mix(SimpleNamespace(RW=dt.RWsig)), v) if hasattr(dt, "RWsig") else ref_w(dt, v)


def vol_target(dt, v: str, tau: float, L: int = 20) -> pd.DataFrame:
    W = ref_w(dt, v)
    vol = c2c(dt, ref_sig(dt, v)).rolling(L).std() * np.sqrt(TD)
    return scale_risk(W, (tau / vol).clip(upper=1.0).fillna(1.0))


def dd_cut(dt, v: str, X: float) -> pd.DataFrame:
    """Drawdown of the strategy itself (theoretical curve, without the cut) worse than −X: half the exposure. Goes back to
    normal when the drawdown gets smaller than −X/2."""
    W = ref_w(dt, v)
    eq = (1 + c2c(dt, ref_sig(dt, v))).cumprod()
    dd = (eq / eq.cummax() - 1).to_numpy()
    s = np.ones(len(dd))
    on = False
    for i, x in enumerate(dd):
        on = (x < -X) if not on else (x < -X / 2)
        s[i] = 0.5 if on else 1.0
    return scale_risk(W, pd.Series(s, index=W.index))


def h6() -> list[dict]:
    rows = []
    for v in ("u", "l"):
        m = 2.0 if v == "l" else 1.0
        for tau in [0.10 * m * G**i for i in range(7)]:
            rows.append(trial("h6", "voltarget", f"vol target {tau:.1%} (20 d)", round(tau, 4),
                              lambda dt, v, tau=tau: vol_target(dt, v, tau), v))
        for X in [0.07 * m * G**i for i in range(6)]:
            rows.append(trial("h6", "dd_cut", f"cut 50% if drawdown exceeds {X:.1%}", round(X, 4),
                              lambda dt, v, X=X: dd_cut(dt, v, X), v))
    save(rows, "h6")
    return summarize(rows, ["voltarget", "dd_cut"], "h6")


def cmd_ref():
    for v in ("u", "l"):
        r = ref(v)
        print(v, {k: round(float(x), 4) for k, x in r.items() if not k.startswith("_")})
        r["_eq"].to_frame("net").join(r["_gq"].rename("gross")).to_csv(OUT / f"ref_{v}.csv")
    pd.DataFrame([{"version": v, **{k: x for k, x in ref(v).items() if not k.startswith("_")}} for v in ("u", "l")]
                 ).to_csv(OUT / "reference.csv", index=False)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    todo = sys.argv[1:] or ["ref"]
    if todo == ["all"]:
        todo = ["ref", "h1", "h2", "h3", "h4", "h5", "h6"]
    for t in todo:
        if t == "ref":
            cmd_ref()
        else:
            print(f"\n===== {t}")
            df = globals()[t]()
            show(df.assign(config=df.config.str.slice(0, 44)))
            print(df[["config", "version", "neighbors_ok", "verdict"] + [c for c in df if c.startswith("wf_d")]]
                  .round(3).to_string(index=False))
