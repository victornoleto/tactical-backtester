"""Telltale: ratio between the strategy's equity and the benchmark's (QQQ or SPY). Above 1, the strategy
is ahead; the slope shows who is winning over that stretch.

    python -m scripts.portfolio.telltale check     # proxies and models × real ETFs; width of the execution gap
    python -m scripts.portfolio.telltale build     # long history (1988 →) of each strategy, in two execution modes
    python -m scripts.portfolio.telltale roll      # rolling windows of 3/5/10/15/20/30 years (start month by month) and all start × end pairs
    python -m scripts.portfolio.telltale mc        # Monte Carlo by horizon (block resampling, three scenarios)
    python -m scripts.portfolio.telltale edge      # how much of the historical edge must survive to stay ahead
    python -m scripts.portfolio.telltale stats     # return and drawdown of each strategy over the long history
    python -m scripts.portfolio.telltale port      # total portfolio (55 GDE / 45 RSST + sleeve) against QQQ, SPY and the core itself
    python -m scripts.portfolio.telltale rebal     # rebalancing: never × annual × band × annual + band
    python -m scripts.portfolio.telltale figs      # figures 17–22 of REPORT.md

Long history. The rules run since 1988 with the assets that did not exist rebuilt:
- SPY and QQQ before launch: simulated total-return series from testfol.io (close only);
- leveraged and inverse ETFs: L × index − (L − 1) × interest − drag calibrated over the period in which the ETF exists;
- SHY, IEF, TLT, BND: Vanguard funds (VFISX, VFITX, VUSTX, VBMFX) and, before them, a par bond
  repriced every day with the Treasury yield (FRED);
- BIL and SHV: 3-month T-bill (FRED).
Where there is no real opening price (QQQ before Mar/1999, SPY before 1993, funds), the order "at the
next day's open" is simulated in two ways: `opt` (executes at the close of the signal day itself,
optimistic) and `pess` (executes at the next day's close, pessimistic). The truth lies between the two.
Outputs in output/portfolio/telltale/.
"""
from __future__ import annotations

import argparse
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from tbt import portfolio as pf
from tbt.ohlc import ROOT, load_panels
from tbt.sim import simulate
from scripts.portfolio.core_portfolio import CORES, _yf, stack_panels
from scripts.robust.robustness import SPECS, Spec

OUT = Path("output/portfolio/telltale")
PROXY = ROOT / "data" / "proxy"
TD = 252
REAL0 = pd.Timestamp("1999-04-01")          # from here on QQQ and SPY have a real open
ETF0 = pd.Timestamp("2011-02-23")           # from here on all ETFs are real
LEVX = {"TQQQ": ("QQQ", 3), "UPRO": ("SPY", 3), "SQQQ": ("QQQ", -3), "QLD": ("QQQ", 2), "SSO": ("SPY", 2),
        "PSQ": ("QQQ", -1)}
STRATS = ["blend", "blend_lev", "tqqq_ftlt", "yypt", "simple_sp500", "pop_bot", "beat_v2", "qld_ftlt",
          "fdn_xlu", "blend3x_a", "blend3x_b", "blend3x_c"]
HOLD = {"bh_qld": "QLD", "bh_tqqq": "TQQQ", "bh_sso": "SSO", "bh_upro": "UPRO"}
MAIN = ["blend", "blend_lev", "tqqq_ftlt", "yypt", "bh_qld", "bh_tqqq"]
NAMES = {"blend": "Blend 4 (no 3x)", "blend_lev": "Leveraged Blend 4", "tqqq_ftlt": "TQQQ FTLT", "yypt": "YYPT TQQQ FTLT",
         "simple_sp500": "Simple S&P 500", "pop_bot": "Pop Bot", "beat_v2": "Beat The Market V2", "qld_ftlt": "QLD FTLT",
         "fdn_xlu": "FDN vs XLU", "blend3x_a": "Blend 3x A", "blend3x_b": "Blend 3x B", "blend3x_c": "Blend 3x C",
         "bh_qld": "Hold only QLD (2x)", "bh_tqqq": "Hold only TQQQ (3x)", "bh_sso": "Hold only SSO (2x S&P)",
         "bh_upro": "Hold only UPRO (3x S&P)"}
HORIZONS = (3, 5, 10, 15, 20, 30)
CORE = CORES["A: 55 GDE / 45 RSST"]


# ---------------------------------------------------------------- data
def fred(sid: str) -> pd.Series:
    """Daily FRED series (as a fraction, not %), cached in data/proxy/."""
    PROXY.mkdir(parents=True, exist_ok=True)
    f = PROXY / f"FRED_{sid}.csv"
    if not f.exists():
        req = urllib.request.Request(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}",
                                     headers={"User-Agent": "Mozilla/5.0"})
        f.write_bytes(urllib.request.urlopen(req, timeout=90).read())
    d = pd.read_csv(f, index_col=0, parse_dates=True, na_values=".")
    return d.iloc[:, 0].astype(float).dropna() / 100           # bond-market holidays come empty


def par_bond(y: pd.Series, m: float) -> pd.Series:
    """Daily return of a par bond with maturity `m` years, repriced with the day's yield (plus the coupon)."""
    y0 = y.shift(1)
    disc = (1 + y / 2) ** (-2 * m)
    return y0 / y * (1 - disc) + disc - 1 + y0 / TD


def _back(C: pd.DataFrame, t: str, *sources: pd.Series) -> None:
    """Extends C[t] backwards by chaining returns (the first source that has the day wins)."""
    r = sources[0]
    for s in sources[1:]:
        r = r.where(r.notna(), s)
    v, rr = C[t].to_numpy().copy(), r.to_numpy()
    i = int(np.argmax(np.isfinite(v)))
    while i > 0 and np.isfinite(rr[i]):
        v[i - 1] = v[i] / (1 + rr[i])
        i -= 1
    C[t] = v


@lru_cache(maxsize=None)
def long_panels(mode: str = "opt"):
    """(close, open, daily interest, calibration). mode: opt | pess (only where the real open is missing); with "!" at the
    end, the rule applies to every day (used to measure the width of the gap where the real open exists)."""
    tick = sorted(set().union(*[Spec(SPECS[k]["ids"], remap=SPECS[k].get("remap")).tickers() for k in STRATS])
                  | set(LEVX) | {"QQQ", "SPY", "BIL", "SHV"})
    Cf, Of, _ = load_panels(tick)
    sim = pd.read_csv("data/prices.csv", index_col=0, parse_dates=True)
    spy0 = Cf["SPY"].first_valid_index()
    idx = sim.index[sim.index < spy0].append(Cf.index[Cf.index >= spy0])
    C, O = Cf.reindex(idx).copy(), Of.reindex(idx).copy()
    sr = sim.reindex(idx).pct_change()
    _back(C, "SPY", sr["SPY"])
    _back(C, "QQQ", sr["QQQ"])
    # interest: BIL when it exists; before that, 3-month T-bill
    d = fred("DTB3").reindex(idx, method="ffill")
    rf = C["BIL"].pct_change().where(C["BIL"].pct_change().notna(), (365 * d / (360 - 91 * d)) / TD)
    rf = rf.fillna(0.0)
    cal = []

    def note(t, model, what):
        real = Cf[t].reindex(idx).pct_change()
        ov = real.notna() & model.notna()
        if ov.sum() > 250:
            a, b = real[ov], model[ov]
            cal.append({"asset": t, "model": what, "overlap since": a.index[0].date(), "days": int(ov.sum()),
                        "real CAGR": (1 + a).prod() ** (TD / len(a)) - 1, "model CAGR": (1 + b).prod() ** (TD / len(b)) - 1,
                        "daily correlation": float(a.corr(b))})

    y2, y7, y10, y30 = (fred(s).reindex(idx, method="ffill") for s in ("DGS2", "DGS7", "DGS10", "DGS30"))
    synth = {"SHY": par_bond(y2, 2), "IEF": (par_bond(y7, 7) + par_bond(y10, 10)) / 2, "TLT": par_bond(y30, 25)}
    synth["BND"] = 0.5 * synth["IEF"] + 0.5 * synth["SHY"]
    fund = {t: _yf(f).reindex(idx).ffill(limit=3).pct_change() for t, f in
            (("SHY", "VFISX"), ("IEF", "VFITX"), ("TLT", "VUSTX"), ("BND", "VBMFX"))}
    for t in ("SHY", "IEF", "TLT", "BND"):
        if t in C:
            note(t, fund[t], f"Vanguard fund ({ {'SHY': 'VFISX', 'IEF': 'VFITX', 'TLT': 'VUSTX', 'BND': 'VBMFX'}[t] })")
            note(t, synth[t], "par bond with the Treasury yield (FRED)")
            _back(C, t, fund[t], synth[t])
    for t in ("BIL", "SHV"):
        if t in C:
            _back(C, t, rf)
    for t, (u, L) in LEVX.items():
        if t not in C:
            continue
        ru = C[u].pct_change()
        model = L * ru - (L - 1) * rf
        rr = Cf[t].reindex(idx).pct_change()
        ov = rr.notna()
        k = float((model[ov] - rr[ov]).mean())
        note(t, model - k, f"{L} × {u} − {L - 1} × interest − drag of {k * TD:.2%} p.a.")
        _back(C, t, model - k)
        gap = O[u] / C[u].shift(1) - 1
        O[t] = O[t].where(O[t].notna(), C[t].shift(1) * (1 + L * gap))
    alt = C.shift(1) if mode.startswith("opt") else C
    if mode.endswith("!"):
        O = alt.copy()
    else:
        O = O.where(O.notna() | C.isna(), alt)
    O = O.where(O.notna() | C.isna(), C)                              # first day of each series
    return C, O, rf, pd.DataFrame(cal)


def run_strategy(args):
    key, mode = args
    C, O, rf, _ = long_panels(mode)
    if key in HOLD:
        s = C[HOLD[key]].dropna()
        return key, mode, s, s
    spec = Spec(SPECS[key]["ids"], remap=SPECS[key].get("remap"))
    tk = sorted(spec.tickers() | {"QQQ", "SPY"})
    Cs, Os = C[tk], O[tk]
    first = Cs.notna().all(axis=1).idxmax()
    W = spec(Cs).loc[first:]
    Cs, Os = Cs.loc[first:], Os.loc[first:]
    s = simulate(W, Os, Cs, exec="next_open", cost_bps=5, start=Cs.index[260])
    return key, mode, s.gross.equity, s.net.equity


def curves(mode: str = "opt") -> pd.DataFrame:
    return pd.read_csv(OUT / f"curves_{mode.replace('!', '_all')}.csv", index_col=0, parse_dates=True)


def series(df: pd.DataFrame, key: str, basis: str = "gross", start=None) -> pd.Series:
    s = df[f"{key}|{basis}"].dropna()
    return s.loc[start:] if start is not None else s


# ---------------------------------------------------------------- build / check
def cmd_build(a):
    modes = ["opt", "pess", "opt!", "pess!"]
    jobs = [(k, m) for m in modes for k in STRATS + list(HOLD)]
    with ProcessPoolExecutor(a.jobs) as ex:
        res = list(ex.map(run_strategy, jobs))
    for m in modes:
        C, _, rf, cal = long_panels(m)
        d = {"QQQ|gross": C["QQQ"], "SPY|gross": C["SPY"], "rf": rf}
        for k, mm, g, n in res:
            if mm == m:
                d[f"{k}|gross"], d[f"{k}|net"] = g, n
        pd.DataFrame(d).to_csv(OUT / f"curves_{m.replace('!', '_all')}.csv")
    cal.to_csv(OUT / "calibration.csv", index=False)
    df = curves("opt")
    print(pd.Series({k: series(df, k).index[0].date() for k in STRATS + list(HOLD)}).to_string())


def _cagr(s: pd.Series) -> float:
    return (s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1


def _mdd(s: pd.Series) -> float:
    return float((s / s.cummax() - 1).min())


def cmd_check(a):
    C, O, rf, cal = long_panels("opt")
    print(cal.round(4).to_string(index=False))
    sim = pd.read_csv("data/prices.csv", index_col=0, parse_dates=True)
    for t, end in (("QLD", "2006-06-20"), ("TQQQ", "2010-02-10")):
        x, y = C[t].loc["1988-01-04":end], sim[t].loc["1988-01-04":end]
        print(f"{t} 1988 → {end}: model {_cagr(x):.2%} (DD {_mdd(x):.1%}) | testfol {_cagr(y):.2%} (DD {_mdd(y):.1%}) | "
              f"correlation {x.pct_change().corr(y.pct_change()):.4f}")
    print("mean interest p.a.:", (rf.groupby(rf.index.year).sum()).round(3).loc[[1988, 1990, 1995, 2000, 2005, 2010, 2020, 2024]].to_dict())
    if (OUT / "curves_opt.csv").exists():
        real, o, p = curves("opt"), curves("opt!"), curves("pess!")
        rows = []
        for k in STRATS:
            st = max(series(real, k).index[0], REAL0)
            for lab, st2 in (("1999 →", st), ("2011 →", max(st, ETF0))):
                r = {"strategy": NAMES[k], "period": lab, "since": st2.date()}
                for nm, df in (("real open", real), ("optimistic", o), ("pessimistic", p)):
                    s = series(df, k, "gross", st2)
                    r[f"CAGR {nm}"], r[f"Max DD {nm}"] = _cagr(s), _mdd(s)
                rows.append(r)
        df = pd.DataFrame(rows)
        df.to_csv(OUT / "execution_gap.csv", index=False)
        print(df.round(3).to_string(index=False))


# ---------------------------------------------------------------- rolling windows
def month_starts(idx: pd.DatetimeIndex) -> np.ndarray:
    ym = idx.year * 12 + idx.month
    return np.flatnonzero(np.r_[True, ym[1:] != ym[:-1]])


def window_ratios(s: pd.Series, b: pd.Series, h: int, exit_s: float = 0.0, exit_b: float = 0.0, tax: float = 0.15):
    """Final strategy/benchmark ratio of each `h`-year window, starting on the 1st trading day of each month.
    exit_*: fraction of the window's gain that still pays tax on exit (1 for buy and hold)."""
    j = pd.concat([s, b], axis=1).dropna()
    idx = j.index
    S, B = j.iloc[:, 0].to_numpy(), j.iloc[:, 1].to_numpy()
    ms = month_starts(idx)
    ends = idx.searchsorted(idx[ms] + pd.DateOffset(years=h))
    ok = ends < len(idx)
    ms, ends = ms[ok], ends[ok]
    gs, gb = S[ends] / S[ms], B[ends] / B[ms]
    gs = gs - tax * exit_s * np.clip(gs - 1, 0, None)
    gb = gb - tax * exit_b * np.clip(gb - 1, 0, None)
    return pd.Series(gs / gb, index=idx[ms])


def _roll_rows(name, s, b, bench, basis, series_name, exit_s=0.0, exit_b=0.0, horizons=HORIZONS):
    rows = []
    for h in horizons:
        r = window_ratios(s, b, h, exit_s, exit_b)
        if len(r) < 6:
            continue
        rows.append({"strategy": name, "benchmark": bench, "basis": basis, "series": series_name, "years": h, "windows": len(r),
                     "first start": r.index[0].date(), "last start": r.index[-1].date(),
                     "P(strategy > benchmark)": float((r > 1).mean()), "ratio median": float(r.median()),
                     "ratio p10": float(r.quantile(.1)), "ratio min": float(r.min()), "ratio max": float(r.max()),
                     "worst start": r.idxmin().date(), "median annual difference": float(r.median() ** (1 / h) - 1)})
    return rows


def pair_matrix(s: pd.Series, b: pd.Series) -> pd.DataFrame:
    """Log of the ratio for every (start, end) pair in months: row = start, column = end."""
    j = pd.concat([s, b], axis=1).dropna()
    ms = month_starts(j.index)
    L = np.log(j.iloc[ms, 0].to_numpy() / j.iloc[ms, 1].to_numpy())
    M = L[None, :] - L[:, None]
    M[np.tril_indices(len(L))] = np.nan
    return pd.DataFrame(M, index=j.index[ms], columns=j.index[ms])


def telltale_stats(s: pd.Series, b: pd.Series) -> dict:
    j = pd.concat([s, b], axis=1).dropna()
    t = j.iloc[:, 0] / j.iloc[:, 1]
    t = t / t.iloc[0]
    dd = t / t.cummax() - 1
    under = (dd < 0).astype(int)
    run = under.groupby((under == 0).cumsum()).cumsum()
    return {"telltale final": float(t.iloc[-1]), "telltale worst drawdown": float(dd.min()), "at the bottom on": dd.idxmin().date(),
            "longest period without a new high (years)": float(run.max() / TD),
            "% of time more than 20% below the previous high": float((dd < -0.2).mean())}


def cmd_roll(a):
    rows, st, pairs = [], [], []
    sets = [("real open (Apr/1999 →)", "opt", REAL0), ("1987 →, executes at the signal's close", "opt", None), ("1987 →, executes at the next close", "pess", None),
            ("real ETFs (Feb/2011 →)", "opt", ETF0)]
    for lab, mode, start in sets:
        df = curves(mode)
        for k in STRATS + list(HOLD):
            for basis in ("gross", "net"):
                s = series(df, k, basis, start)
                if start is None and s.index[0] > pd.Timestamp("1990-01-01"):
                    continue                                           # no long history (FDN only exists since 2006)
                ex_s = 1.0 if (k in HOLD and basis == "net") else 0.0
                for bn in ("QQQ", "SPY"):
                    b = df[f"{bn}|gross"]
                    rows += _roll_rows(NAMES[k], s, b, bn, "pre-tax" if basis == "gross" else "after tax", lab, ex_s,
                                       1.0 if basis == "net" else 0.0)
                    if basis == "gross":
                        st.append({"strategy": NAMES[k], "benchmark": bn, "series": lab, "since": s.index[0].date(),
                                   **telltale_stats(s, b)})
                        if bn == "QQQ" and lab.startswith(("real open", "real ETFs")):
                            M = pair_matrix(s, b).to_numpy()
                            n = M.shape[0]
                            length = (np.arange(n)[None, :] - np.arange(n)[:, None]) / 12
                            for lo, hi in ((1, 3), (3, 5), (5, 10), (10, 15), (15, 20), (20, 40), (1, 40)):
                                m = M[(length >= lo) & (length < hi)]
                                if len(m) > 20:
                                    pairs.append({"strategy": NAMES[k], "series": lab, "duration (years)": f"{lo}–{hi}" if hi < 40 else (f"{lo}+" if lo > 1 else "all (≥ 1 year)"),
                                                  "start × end pairs": int(len(m)), "P(strategy > QQQ)": float((m > 0).mean()),
                                                  "ratio median": float(np.exp(np.median(m)))})
    pd.DataFrame(rows).to_csv(OUT / "windows.csv", index=False)
    pd.DataFrame(st).to_csv(OUT / "telltale_summary.csv", index=False)
    pd.DataFrame(pairs).to_csv(OUT / "pairs.csv", index=False)
    r = pd.DataFrame(rows)
    x = r[(r.benchmark == "QQQ") & (r.basis == "pre-tax") & r["strategy"].isin([NAMES[k] for k in MAIN])]
    print(x.pivot_table(index=["series", "strategy"], columns="years", values="P(strategy > benchmark)", sort=False).round(2).to_string())
    print(x.pivot_table(index=["series", "strategy"], columns="years", values="ratio median", sort=False).round(2).to_string())
    print(x.pivot_table(index=["series", "strategy"], columns="years", values="ratio min", sort=False).round(2).to_string())
    print(pd.DataFrame(st)[lambda d: (d.benchmark == "QQQ")].round(3).to_string(index=False))


# ---------------------------------------------------------------- Monte Carlo
def boot_idx(n: int, length: int, block: float, paths: int, rng) -> np.ndarray:
    """Stationary-bootstrap indices, vectorized: (paths, length)."""
    t = np.arange(length)
    restart = rng.random((paths, length)) < 1.0 / block
    restart[:, 0] = True
    last = np.maximum.accumulate(np.where(restart, t, 0), axis=1)
    base = rng.integers(0, n, (paths, length), dtype=np.int32)
    return (np.take_along_axis(base, last, axis=1) + t - last) % n


def mc_table(curv: dict, benches: dict, label: str, horizons=HORIZONS, blocks=(20, 120), paths: int = 3000,
             exit_frac: dict | None = None, seed: int = 7, tax: float = 0.15) -> list[dict]:
    """curv: name → (pre-tax curve, after-tax curve). Resamples the daily returns of all series together.
    Scenarios: historical; half of the mean excess return over the benchmark; no excess at all."""
    exit_frac = exit_frac or {}
    cols, names = {}, list(curv)
    for k, (g, n) in curv.items():
        cols[f"{k}|g"], cols[f"{k}|n"] = g.pct_change(), n.pct_change()
    for b, s in benches.items():
        cols[f"B|{b}"] = s.pct_change()
    R = pd.DataFrame(cols).dropna()
    n_hist = len(R)
    hd = [h * TD for h in horizons]
    L = max(hd)
    rows = []
    for block in blocks:
        rng = np.random.default_rng(seed)
        acc: dict = {}
        for _ in range(paths // 500):
            IX = boot_idx(n_hist, L, block, 500, rng)
            cb = {b: np.cumsum(np.log1p(R[f"B|{b}"].to_numpy())[IX], axis=1)[:, [d - 1 for d in hd]] for b in benches}
            for k in names:
                for basis in ("g", "n"):
                    r = R[f"{k}|{basis}"].to_numpy()
                    for b in benches:
                        exc = r.mean() - R[f"B|{b}"].to_numpy().mean()
                        for sc, shift in (("historical", 0.0), ("half the excess", 0.5 * exc), ("no excess", exc)):
                            if basis == "n" and sc == "half the excess":
                                continue
                            cs = np.cumsum(np.log1p(np.clip(r - shift, -0.999, None))[IX], axis=1)[:, [d - 1 for d in hd]]
                            gs, gb = np.exp(cs), np.exp(cb[b])
                            if basis == "n":
                                gs = gs - tax * exit_frac.get(k, 0.0) * np.clip(gs - 1, 0, None)
                                gb = gb - tax * np.clip(gb - 1, 0, None)
                            acc.setdefault((k, basis, b, sc), []).append(gs / gb)
        for (k, basis, b, sc), parts in acc.items():
            ratio = np.vstack(parts)
            for j, h in enumerate(horizons):
                x = ratio[:, j]
                rows.append({"sample": label, "blocks (days)": block, "strategy": k, "benchmark": b,
                             "basis": "pre-tax" if basis == "g" else "after tax", "scenario": sc, "years": h,
                             "P(strategy > benchmark)": float((x > 1).mean()), "ratio median": float(np.median(x)),
                             "ratio p5": float(np.quantile(x, .05)), "ratio p95": float(np.quantile(x, .95)),
                             "P(less than half the benchmark)": float((x < 0.5).mean()),
                             "P(more than double the benchmark)": float((x > 2).mean())})
    return rows


def _mc_job(args):
    lab, mode, start, keys = args
    df = curves(mode)
    curv = {NAMES[k]: (series(df, k, "gross", start), series(df, k, "net", start)) for k in keys}
    benches = {b: df[f"{b}|gross"].loc[start:] for b in ("QQQ", "SPY")}
    return mc_table(curv, benches, lab, exit_frac={NAMES[k]: 1.0 for k in HOLD})


def cmd_mc(a):
    df = curves("opt")
    long_keys = [k for k in STRATS + list(HOLD) if series(df, k).index[0] < pd.Timestamp("1990-01-01")]
    allk = STRATS + list(HOLD)
    jobs = [("1987–2026, signal's close", "opt", None, long_keys),
            ("1987–2026, next close", "pess", None, long_keys),
            ("1999–2026 (real open)", "opt", REAL0, long_keys),
            ("2011–2026 (real ETFs)", "opt", ETF0, allk)]
    with ProcessPoolExecutor(min(a.jobs, len(jobs))) as ex:
        rows = [r for rr in ex.map(_mc_job, jobs) for r in rr]
    mc = pd.DataFrame(rows)
    mc.to_csv(OUT / "mc.csv", index=False)
    x = mc[(mc.benchmark == "QQQ") & (mc.basis == "pre-tax") & (mc["blocks (days)"] == 120) & mc["strategy"].isin([NAMES[k] for k in MAIN])]
    for sc in ("historical", "half the excess", "no excess"):
        print("==", sc)
        print(x[x["scenario"] == sc].pivot_table(index=["sample", "strategy"], columns="years", values="P(strategy > benchmark)", sort=False).round(2).to_string())
    print(x[x["scenario"] == "historical"].pivot_table(index=["sample", "strategy"], columns="years", values="ratio median", sort=False).round(2).to_string())
    print(x[x["scenario"] == "historical"].pivot_table(index=["sample", "strategy"], columns="years", values="P(less than half the benchmark)", sort=False).round(2).to_string())


# ---------------------------------------------------------------- total portfolio
PORT_KEYS = ["blend", "blend_lev", "blend3x_c", "tqqq_ftlt", "bh_tqqq"]
POL = {"never": "never", "annual": "annual (always back to target)", "annual_tol": "annual, only if outside the band",
       "band": "band (checked daily)", "annual_band": "annual + band"}


def _port_sim(args):
    key, f, pol, band, contrib = args
    from scripts.portfolio.leveraged_3x import P

    p = P(key)
    Cf, Of, first = stack_panels(tuple(sorted(set(p.W.columns) | set(CORE) | {"QQQ", "SPY"})), "structural")
    C, O = Cf.loc[first:], Of.loc[first:]
    st = max(ETF0, first)
    kw = dict(contrib=1000.0, contrib_mode="target", initial=1000.0) if contrib else {}
    r = pf.simulate_core_sleeve(p.W, O, C, CORE, sleeve=f, policy=pol, band=band, start=st, **kw)
    from scripts.portfolio.core_portfolio import risk_free

    rf = risk_free(C.index)
    g, n = r.stats("gross", rf), r.stats("net", rf)
    sh = (r.net.sleeve / r.net.equity).iloc[21:]
    yrs = (r.net.equity.index[-1] - r.net.equity.index[0]).days / 365.25
    row = {"key": key, "target sleeve": f, "rule": pol, "band": band, "contributions": bool(contrib), "CAGR": g["cagr"],
           "CAGR after tax (liq.)": n["cagr_liq"], "Sharpe after tax − rf": n["sharpe"], "Max DD after tax": n["max_dd"],
           "worst year after tax": n["worst_year"], "min sleeve": float(sh.min()), "mean sleeve": float(sh.mean()),
           "max sleeve": float(sh.max()), "final sleeve": float(sh.iloc[-1]), "rebalances/year": r.net.rebalances / yrs,
           "turnover/year (% of portfolio)": float(r.net.transferred / r.net.equity.mean() / yrs),
           "tax paid (% of final equity)": float(n["tax_paid"] / r.net.equity.iloc[-1]),
           "days with the sleeve outside 20–30%": float(((sh < 0.2) | (sh > 0.3)).mean()) if f == 0.25 else np.nan}
    eq = pd.DataFrame({"gross": r.gross.equity, "net": r.net.equity, "QQQ": C["QQQ"].loc[st:], "SPY": C["SPY"].loc[st:],
                       "sleeve": r.net.sleeve / r.net.equity})
    return row, eq


def cmd_port(a):
    jobs = [(k, f, "annual", 0.05, False) for k in PORT_KEYS for f in (0.0, 0.2, 0.25, 0.3) if f > 0 or k == PORT_KEYS[0]]
    with ProcessPoolExecutor(a.jobs) as ex:
        res = list(ex.map(_port_sim, jobs))
    base = res[0][1]
    rows, curv, st = [], {}, []
    benches = {"QQQ": base["QQQ"], "SPY": base["SPY"], "55/45 core alone": base["gross"]}
    bench_net = {"QQQ": base["QQQ"], "SPY": base["SPY"], "55/45 core alone": base["net"]}
    for (key, f, *_), (row, eq) in zip(jobs, res):
        nm = "55 GDE / 45 RSST core alone" if f == 0 else f"{NAMES[key]}, {f:.0%} sleeve"
        curv[nm] = (eq["gross"], eq["net"])
        for bn in benches:
            if f == 0 and bn.startswith("55/45"):
                continue
            rows += _roll_rows(nm, eq["gross"], benches[bn], bn, "pre-tax", "Feb/2011 →", horizons=(3, 5, 10, 15))
            rows += _roll_rows(nm, eq["net"], bench_net[bn], bn, "after tax", "Feb/2011 →", 1.0 - f, 1.0, horizons=(3, 5, 10, 15))
            st.append({"portfolio": nm, "benchmark": bn, **telltale_stats(eq["gross"], benches[bn])})
        eq.to_csv(OUT / f"port_{key}_{int(f * 100)}.csv")
    pd.DataFrame(rows).to_csv(OUT / "port_windows.csv", index=False)
    pd.DataFrame(st).to_csv(OUT / "port_telltale_summary.csv", index=False)
    mc = pd.DataFrame(mc_table(curv, {k: v for k, v in benches.items()}, "2011–2026", horizons=(5, 10, 20, 30),
                               exit_frac={k: (1.0 if "alone" in k else 0.75) for k in curv}))
    mc.to_csv(OUT / "port_mc.csv", index=False)
    r = pd.DataFrame(rows)
    x = r[r.basis == "pre-tax"]
    print(x.pivot_table(index=["benchmark", "strategy"], columns="years", values="P(strategy > benchmark)", sort=False).round(2).to_string())
    print(x.pivot_table(index=["benchmark", "strategy"], columns="years", values="ratio median", sort=False).round(2).to_string())
    m = mc[(mc.basis == "pre-tax") & (mc["blocks (days)"] == 120)]
    for sc in ("historical", "no excess"):
        print("== MC", sc)
        print(m[m["scenario"] == sc].pivot_table(index=["benchmark", "strategy"], columns="years", values="P(strategy > benchmark)", sort=False).round(2).to_string())


# ---------------------------------------------------------------- rebalancing
def _rebal_mc(args):
    key, pol, band = args
    from scripts.portfolio.leveraged_3x import P

    p = P(key)
    Cf, Of, first = stack_panels(tuple(sorted(set(p.W.columns) | set(CORE) | {"QQQ", "SPY"})), "structural")
    C, O = Cf.loc[first:], Of.loc[first:]
    st = max(ETF0, first)
    base = pf.simulate_core_sleeve(p.W, O, C, CORE, sleeve=0.0, start=st)
    solo = pf.simulate_core_sleeve(p.W, O, C, CORE, sleeve=1.0, start=st)
    r_core, r_s = base.gross.equity.pct_change().iloc[1:], solo.net.equity.pct_change().iloc[1:]
    j = pd.concat([r_core, r_s], axis=1).dropna()
    rows = []
    for sc, rs in (("historical", r_s), ("sleeve with no edge", r_s - j.iloc[:, 1].mean() + j.iloc[:, 0].mean())):
        d = pf.joint_bootstrap(r_core, rs, fractions=(0.0, 0.2, 0.25, 0.3), policy=pol, band=band, n_paths=2000,
                               mean_block=20, seed=3)
        for f, x in d.groupby("f"):
            if f == 0:
                continue
            rows.append({"key": key, "target sleeve": f, "rule": pol, "band": band, "scenario": sc, "CAGR median": x.cagr.median(),
                         "CAGR p5": x.cagr.quantile(.05), "Max DD median": x.max_dd.median(), "Max DD p5 (worst)": x.max_dd.quantile(.05),
                         "P(DD worse than −40%)": float((x.max_dd < -0.4).mean()), "P(DD worse than −50%)": float((x.max_dd < -0.5).mean()),
                         "final sleeve median": x.sleeve_final.median(), "final sleeve p95": x.sleeve_final.quantile(.95),
                         "final sleeve max": x.sleeve_final.max()})
    return rows


def cmd_rebal(a):
    pols = [("never", 0.05), ("annual", 0.05), ("annual_tol", 0.05), ("band", 0.05), ("annual_band", 0.05), ("band", 0.10),
            ("annual_band", 0.10)]
    jobs = [(k, f, pol, band, c) for k in PORT_KEYS for f in (0.2, 0.25, 0.3) for pol, band in pols for c in (False, True)]
    with ProcessPoolExecutor(a.jobs) as ex:
        res = list(ex.map(_port_sim, jobs))
        mc = [r for rr in ex.map(_rebal_mc, [(k, pol, band) for k in PORT_KEYS for pol, band in pols]) for r in rr]
    h = pd.DataFrame([r for r, _ in res])
    h.insert(1, "strategy", h.key.map(NAMES))
    h.to_csv(OUT / "rebal_history.csv", index=False)
    m = pd.DataFrame(mc)
    m.insert(1, "strategy", m.key.map(NAMES))
    m.to_csv(OUT / "rebal_mc.csv", index=False)
    for (k, f, pol, band, c), (_, eq) in zip(jobs, res):
        if k == "blend_lev" and f == 0.25 and band == 0.05 and not c:
            eq["sleeve"].to_csv(OUT / f"rebal_sleeve_{pol}.csv")
    x = h[(h["target sleeve"] == 0.25) & ~h.contributions]
    print(x.drop(columns=["key", "target sleeve", "contributions", "CAGR"]).round(3).to_string(index=False))
    x = h[(h["target sleeve"] == 0.25) & h.contributions]
    print(x.drop(columns=["key", "target sleeve", "contributions", "CAGR"]).round(3).to_string(index=False))
    print(m[m["target sleeve"] == 0.25].drop(columns=["key", "target sleeve"]).round(3).to_string(index=False))


# ---------------------------------------------------------------- how much of the edge must survive
def cmd_edge(a):
    """P(strategy > QQQ) as a function of the fraction of the historical excess return that keeps existing."""
    df = curves("opt")
    keys = ["blend", "blend_lev", "tqqq_ftlt", "yypt", "bh_qld", "bh_tqqq"]
    R = pd.DataFrame({k: series(df, k, "gross", REAL0).pct_change() for k in keys} | {"QQQ": df["QQQ|gross"].loc[REAL0:].pct_change()}).dropna()
    hz = (5, 10, 20)
    hd = [h * TD - 1 for h in hz]
    rng = np.random.default_rng(11)
    IX = np.vstack([boot_idx(len(R), max(hz) * TD, 120, 500, rng) for _ in range(8)])
    cb = np.cumsum(np.log1p(R["QQQ"].to_numpy())[IX], axis=1)[:, hd]
    rows = []
    for k in keys:
        r = R[k].to_numpy()
        exc = r.mean() - R["QQQ"].to_numpy().mean()
        for keep in np.linspace(0, 1, 9):
            cs = np.cumsum(np.log1p(np.clip(r - (1 - keep) * exc, -0.999, None))[IX], axis=1)[:, hd]
            for j, h in enumerate(hz):
                x = np.exp(cs[:, j] - cb[:, j])
                rows.append({"strategy": NAMES[k], "key": k, "fraction of excess that persists": keep, "years": h,
                             "historical excess p.a. (arithmetic)": exc * TD, "P(strategy > QQQ)": float((x > 1).mean()),
                             "ratio median": float(np.median(x))})
    e = pd.DataFrame(rows)
    e.to_csv(OUT / "mc_edge.csv", index=False)
    print(e[e.years == 10].pivot_table(index="strategy", columns="fraction of excess that persists", values="P(strategy > QQQ)", sort=False).round(2).to_string())
    print(e[e.years == 20].pivot_table(index="strategy", columns="fraction of excess that persists", values="P(strategy > QQQ)", sort=False).round(2).to_string())
    print(e.drop_duplicates("key")[["strategy", "historical excess p.a. (arithmetic)"]].round(3).to_string(index=False))


# ---------------------------------------------------------------- long-history summary
def cmd_stats(a):
    from tbt.portfolio import curve_stats

    rows = []
    for lab, mode, start in (("Apr/1999 → (real open)", "opt", REAL0), ("1987 →, signal's close", "opt", pd.Timestamp("1987-01-13")),
                             ("1987 →, next close", "pess", pd.Timestamp("1987-01-13")), ("Feb/2011 → (real ETFs)", "opt", ETF0),
                             ("dot-com (Mar/2000–Oct/2002)", "opt", pd.Timestamp("2000-03-27")),
                             ("2008 crisis (Oct/2007–Mar/2009)", "opt", pd.Timestamp("2007-10-31"))):
        df = curves(mode)
        end = {"dot-com (Mar/2000–Oct/2002)": "2002-10-09", "2008 crisis (Oct/2007–Mar/2009)": "2009-03-09"}.get(lab)
        rf = df["rf"]
        for k in ["QQQ", "SPY"] + STRATS + list(HOLD):
            for basis in ("gross", "net"):
                col = f"{k}|{basis}"
                if col not in df:
                    continue
                s = df[col].dropna().loc[start:end]
                if len(s) < 200 or s.index[0] > start + pd.Timedelta(days=10):
                    continue
                st = curve_stats(s / s.iloc[0], rf.reindex(s.index))
                rows.append({"series": lab, "strategy": NAMES.get(k, k), "basis": "pre-tax" if basis == "gross" else "after tax",
                             "since": s.index[0].date(), "CAGR": st["cagr"], "vol": st["vol"], "Sharpe − rf": st["sharpe"],
                             "Max DD": st["max_dd"], "total return": s.iloc[-1] / s.iloc[0] - 1, "multiplied by": s.iloc[-1] / s.iloc[0]})
    d = pd.DataFrame(rows)
    d.to_csv(OUT / "long_summary.csv", index=False)
    print(d[d.basis == "pre-tax"].drop(columns=["basis"]).round(3).to_string(index=False))
    # 55/45 × the proportion that equalizes gold and trend (52.6/47.4)
    from scripts.portfolio.core_portfolio import STACK, risk_free

    Cf, Of, first = stack_panels(("GDE", "QQQ", "RSST", "SPY"), "structural")
    C = Cf.loc[max(first, ETF0):]
    rf = risk_free(C.index)
    for nm, w in (("55 GDE / 45 RSST", {"GDE": 0.55, "RSST": 0.45}), ("52.6 GDE / 47.4 RSST", {"GDE": 1 / 1.9, "RSST": 0.9 / 1.9}),
                  ("50 GDE / 50 RSST", {"GDE": 0.5, "RSST": 0.5})):
        eq = sum(w[t] * C[t] / C[t].iloc[0] for t in w)
        st = curve_stats(eq, rf)
        ex = {leg: sum(w[t] * STACK[t].get(leg, 0) for t in w) for leg in ("SPY", "GLD", "TREND")}
        print(nm, {k: round(v, 3) for k, v in ex.items()}, f"CAGR {st['cagr']:.2%} vol {st['vol']:.2%} Sharpe {st['sharpe']:.2f} DD {st['max_dd']:.1%}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "build", "roll", "mc", "edge", "stats", "port", "rebal", "figs"])
    ap.add_argument("--jobs", type=int, default=12)
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    if a.cmd == "figs":
        from scripts.portfolio.telltale_figs import make_all

        return make_all()
    {"check": cmd_check, "build": cmd_build, "roll": cmd_roll, "mc": cmd_mc, "edge": cmd_edge, "stats": cmd_stats,
     "port": cmd_port, "rebal": cmd_rebal}[a.cmd](a)


if __name__ == "__main__":
    main()
