"""Robustness battery and forward projection.

1. Return bootstrap (stationary bootstrap, Politis & Romano), paired with the benchmark:
   distribution of CAGR, max DD and probability of beating the benchmark over a future horizon.
2. Synthetic markets: block-resamples the joint returns (overnight gap + intraday)
   of ALL assets, rebuilds synthetic OHLC and RE-RUNS THE RULE on each path
   (tests the rule on histories that never happened, instead of just reshuffling the result).
3. Block permutation test: shuffles the strategy's position series against the
   real returns -> p-value against random timing with the same exposure. WARNING: for a rule
   chosen by performance a low p-value is automatic (it passes on pure noise after selection);
   the test only serves to discard, never as evidence in favor.
4. Probabilistic Sharpe (PSR) and Deflated Sharpe Ratio (Bailey & López de Prado, 2014), which
   discount the bias of having picked the best of N tested strategies. The DSR depends heavily
   on N and on the variance of the trial Sharpes: report it with more than one choice.
5. Paired Sharpe difference (Jobson-Korkie-Memmel and bootstrap) and Sharpe interval.
6. White Reality Check and Hansen SPA: does the BEST of N strategies beat the benchmark beyond chance?
7. Stability: rolling 3-year windows versus the benchmark and returns by market regime.
"""
from __future__ import annotations

from statistics import NormalDist
from typing import Callable

import numpy as np
import pandas as pd

from tbt.sim import simulate

_N = NormalDist()
TD = 252


# ---------------------------------------------------------------- utilities
def stationary_idx(n_hist: int, length: int, mean_block: float, rng) -> np.ndarray:
    """Indices of a stationary bootstrap (geometric block sizes, mean mean_block)."""
    idx = np.empty(length, dtype=np.int64)
    p = 1.0 / mean_block
    i = rng.integers(n_hist)
    for t in range(length):
        idx[t] = i
        i = rng.integers(n_hist) if rng.random() < p else (i + 1) % n_hist
    return idx


def _path_stats(r: np.ndarray) -> tuple[float, float, float]:
    eq = np.cumprod(1 + r)
    years = len(r) / TD
    cagr = eq[-1] ** (1 / years) - 1 if eq[-1] > 0 else -1.0
    dd = (eq / np.maximum.accumulate(eq) - 1).min()
    sd = r.std()
    return cagr, dd, (r.mean() / sd * np.sqrt(TD) if sd > 0 else np.nan)


# ---------------------------------------------------------------- 1. return bootstrap
def bootstrap_returns(rets: pd.DataFrame, *, years: int = 10, n_paths: int = 2000, mean_block: float = 20,
                      seed: int = 0) -> dict:
    """rets: aligned daily returns (columns = strategy(ies) + benchmark), resampled together."""
    rng = np.random.default_rng(seed)
    R = rets.dropna().to_numpy()
    L = years * TD
    out = {c: {"cagr": [], "max_dd": [], "sharpe": []} for c in rets.columns}
    for _ in range(n_paths):
        ix = stationary_idx(len(R), L, mean_block, rng)
        for j, c in enumerate(rets.columns):
            cg, dd, sh = _path_stats(R[ix, j])
            out[c]["cagr"].append(cg)
            out[c]["max_dd"].append(dd)
            out[c]["sharpe"].append(sh)
    return {c: pd.DataFrame(v) for c, v in out.items()}


def summarize_mc(dist: dict, strat: str, bench: str, *, years: int | None = None, bench_tax: float = 0.15
                 ) -> pd.DataFrame:
    """years: horizon of the paths; if given, adds the comparison against the benchmark
    LIQUIDATED after tax at the end (the strategy with annual tax against gross buy & hold is not an equal basis)."""
    s, b = dist[strat], dist[bench]
    rows = {}
    for name, d in ((strat, s), (bench, b)):
        rows[name] = {
            "CAGR p5": d.cagr.quantile(.05), "CAGR p25": d.cagr.quantile(.25), "CAGR median": d.cagr.median(),
            "CAGR p75": d.cagr.quantile(.75), "CAGR p95": d.cagr.quantile(.95),
            "P(losing money)": (d.cagr < 0).mean(),
            "Max DD median": d.max_dd.median(), "Max DD p5 (worst)": d.max_dd.quantile(.05),
            "P(DD worse than -40%)": (d.max_dd < -0.40).mean(),
            "Sharpe median": d.sharpe.median(),
        }
    rows[strat]["P(beat benchmark on CAGR)"] = (s.cagr.values > b.cagr.values).mean()
    rows[strat]["P(DD smaller than benchmark)"] = (s.max_dd.values > b.max_dd.values).mean()
    if years:
        tot = (1 + b.cagr.values) ** years
        b_liq = (tot - bench_tax * np.maximum(tot - 1, 0.0)) ** (1 / years) - 1
        rows[bench]["CAGR median liquidated after tax"] = float(np.median(b_liq))
        rows[strat]["P(beat benchmark liquidated after tax)"] = (s.cagr.values > b_liq).mean()
    return pd.DataFrame(rows).T


# ---------------------------------------------------------------- 2. synthetic markets
def synthetic_ohlc(O: pd.DataFrame, C: pd.DataFrame, length: int, mean_block: float, rng
                   ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """New (open, close) pair with the same dependence structure across assets (joint blocks)."""
    gap = (O / C.shift(1)).iloc[1:].to_numpy()
    intra = (C / O).iloc[1:].to_numpy()
    ok = np.isfinite(gap).all(axis=1) & np.isfinite(intra).all(axis=1)
    gap, intra = gap[ok], intra[ok]
    ix = stationary_idx(len(gap), length, mean_block, rng)
    g, it = gap[ix], intra[ix]
    close = np.empty((length, C.shape[1]))
    opn = np.empty_like(close)
    prev = np.full(C.shape[1], 100.0)
    for t in range(length):
        opn[t] = prev * g[t]
        close[t] = opn[t] * it[t]
        prev = close[t]
    idx = pd.bdate_range("2000-01-03", periods=length)
    return pd.DataFrame(opn, idx, C.columns), pd.DataFrame(close, idx, C.columns)


def synthetic_test(weight_fn: Callable[[pd.DataFrame], pd.DataFrame], O: pd.DataFrame, C: pd.DataFrame, *,
                   bench: str = "QQQ", years: int = 10, n_paths: int = 200, mean_block: float = 20,
                   warmup: int = 300, cost_bps: float = 5.0, seed: int = 0, tax_rate: float = 0.15,
                   exec: str = "next_open", sim_kw: dict | None = None) -> pd.DataFrame:
    """Strategy and buy & hold are annualized over the SAME year basis (calendar days of the path):
    using `years` for one and calendar days for the other gave the strategy ~0.6 p.p./year of edge."""
    rng = np.random.default_rng(seed)
    kw = {"rebalance": "on_change", **(sim_kw or {})}
    L = years * TD + warmup
    rows = []
    for k in range(n_paths):
        o, c = synthetic_ohlc(O, C, L, mean_block, rng)
        w = weight_fn(c)
        start = c.index[warmup]
        s = simulate(w, o, c, start=start, exec=exec, cost_bps=cost_bps, tax_rate=tax_rate, **kw)
        g, n = s.stats("gross"), s.stats("net")
        bc = c[bench].loc[start:]
        yrs = (bc.index[-1] - bc.index[0]).days / 365.25      # same basis as tbt.metrics.stats
        btot = bc.iloc[-1] / bc.iloc[0]
        bcagr = btot ** (1 / yrs) - 1
        bcagr_after_tax = (btot - tax_rate * max(btot - 1, 0.0)) ** (1 / yrs) - 1   # B&H taxed on liquidation
        bdd = (bc / bc.cummax() - 1).min()
        rows.append({"cagr": g["cagr"], "cagr_after_tax": n["cagr_liq"], "max_dd": g["max_dd"], "sharpe": g["sharpe"],
                     "rot_yr": g["rotations_yr"], "bench_cagr": bcagr, "bench_cagr_after_tax": bcagr_after_tax, "bench_dd": bdd})
    return pd.DataFrame(rows)


def summarize_synth(df: pd.DataFrame) -> pd.DataFrame:
    q = lambda s, p: s.quantile(p)  # noqa: E731
    if "bench_cagr_after_tax" not in df:      # old CSVs: approximation (10 years, liquidated)
        tot = (1 + df.bench_cagr) ** 10
        df = df.assign(bench_cagr_after_tax=(tot - 0.15 * np.maximum(tot - 1, 0.0)) ** 0.1 - 1)
    return pd.DataFrame({
        "strategy": {"CAGR p5": q(df.cagr, .05), "CAGR median": df.cagr.median(), "CAGR p95": q(df.cagr, .95),
                       "CAGR after tax (liq.) median": df.cagr_after_tax.median(), "Max DD median": df.max_dd.median(),
                       "Max DD p5 (worst)": q(df.max_dd, .05), "Sharpe median": df.sharpe.median(),
                       "P(losing money)": (df.cagr < 0).mean(),
                       "P(beat B&H on CAGR)": (df.cagr > df.bench_cagr).mean(),
                       "P(beat B&H on CAGR after tax)": (df.cagr_after_tax > df.bench_cagr_after_tax).mean(),
                       "P(DD smaller than B&H)": (df.max_dd > df.bench_dd).mean()},
        "B&H": {"CAGR p5": q(df.bench_cagr, .05), "CAGR median": df.bench_cagr.median(),
                "CAGR p95": q(df.bench_cagr, .95), "CAGR after tax (liq.) median": df.bench_cagr_after_tax.median(),
                "Max DD median": df.bench_dd.median(),
                "Max DD p5 (worst)": q(df.bench_dd, .05), "P(losing money)": (df.bench_cagr < 0).mean()},
    })


# ---------------------------------------------------------------- 3. block permutation
def permutation_test(weights: pd.DataFrame, O: pd.DataFrame, C: pd.DataFrame, *, start, n_perm: int = 300,
                     block: int = 60, cost_bps: float = 5.0, seed: int = 0) -> dict:
    """Shuffles blocks of `block` days of the target-weight series (keeps the average exposure and typical
    position duration) and compares the Sharpe with that of the real strategy.

    p = (k + 1) / (n + 1), which is never zero. It is not evidence in favor of a rule chosen by
    performance: half of the non-chosen symphonies and 71% of the rules selected on pure noise
    have p < 0.05 (see reports/audit.md, M3)."""
    rng = np.random.default_rng(seed)
    W = weights.reindex(C.index).ffill().fillna(0.0).loc[start:]
    real = simulate(W, O, C, start=start, exec="next_open", cost_bps=cost_bps, tax_rate=0).stats("gross")
    n = len(W)
    nb = int(np.ceil(n / block))
    sh, cg = [], []
    for _ in range(n_perm):
        order = rng.permutation(nb)
        ix = np.concatenate([np.arange(b * block, min((b + 1) * block, n)) for b in order])[:n]
        Wp = pd.DataFrame(W.to_numpy()[ix], W.index, W.columns)
        s = simulate(Wp, O, C, start=start, exec="next_open", cost_bps=cost_bps, tax_rate=0,
                     with_net=False).stats("gross")
        sh.append(s["sharpe"])
        cg.append(s["cagr"])
    sh, cg = np.array(sh), np.array(cg)
    return {"sharpe_real": real["sharpe"], "sharpe_perm_median": float(np.median(sh)),
            "sharpe_perm_p95": float(np.quantile(sh, .95)), "p_value_sharpe": float(((sh >= real["sharpe"]).sum() + 1) / (n_perm + 1)),
            "cagr_real": real["cagr"], "cagr_perm_median": float(np.median(cg)),
            "p_value_cagr": float(((cg >= real["cagr"]).sum() + 1) / (n_perm + 1))}


# ---------------------------------------------------------------- 4. PSR / DSR
def _moments(r: pd.Series):
    r = r.dropna()
    sr = r.mean() / r.std()
    z = (r - r.mean()) / r.std()
    return sr, float((z**3).mean()), float((z**4).mean()), len(r)


def psr(r: pd.Series, sr_bench_annual: float = 0.0) -> float:
    """P(true Sharpe > sr_bench) given the observed Sharpe, skewness and kurtosis."""
    sr, sk, ku, T = _moments(r)
    sb = sr_bench_annual / np.sqrt(TD)
    den = np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr**2)
    return _N.cdf((sr - sb) * np.sqrt(T - 1) / den)


def deflated_sharpe(r: pd.Series, n_trials: int, trial_sharpes_annual: np.ndarray) -> dict:
    """DSR: PSR against the maximum Sharpe expected among n_trials skill-less strategies."""
    v = np.var(np.asarray(trial_sharpes_annual) / np.sqrt(TD), ddof=1)
    g = 0.5772156649
    sr0 = np.sqrt(v) * ((1 - g) * _N.inv_cdf(1 - 1 / n_trials) + g * _N.inv_cdf(1 - 1 / (n_trials * np.e)))
    sr, sk, ku, T = _moments(r)
    den = np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr**2)
    return {"sharpe_annual": sr * np.sqrt(TD), "sharpe_expected_by_chance": sr0 * np.sqrt(TD),
            "DSR": _N.cdf((sr - sr0) * np.sqrt(T - 1) / den)}


# ---------------------------------------------------------------- 5. Sharpe: interval and paired difference
def sharpe_ci(r: pd.Series, *, n_boot: int = 3000, block: float = 20, seed: int = 0, level: float = 0.95) -> tuple:
    """(annual Sharpe, lower bound, upper bound) via stationary bootstrap."""
    x = pd.Series(r).dropna().to_numpy()
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot)
    for b in range(n_boot):
        y = x[stationary_idx(len(x), len(x), block, rng)]
        out[b] = y.mean() / y.std()
    a = (1 - level) / 2
    return (float(x.mean() / x.std() * np.sqrt(TD)), float(np.quantile(out, a) * np.sqrt(TD)),
            float(np.quantile(out, 1 - a) * np.sqrt(TD)))


def sharpe_diff_test(rs: pd.Series, rb: pd.Series, *, n_boot: int = 3000, block: float = 20, seed: int = 0) -> dict:
    """Sharpe difference between two PAIRED series (strategy and benchmark on the same days).

    Jobson-Korkie with the Memmel correction (one-sided p of Sharpe_s > Sharpe_b) and paired
    stationary bootstrap (P(diff > 0) and 95% CI). The PSR against the benchmark Sharpe treats that
    Sharpe as a known constant; this test does not."""
    j = pd.concat([pd.Series(rs), pd.Series(rb)], axis=1, keys=["s", "b"]).dropna()
    a, b = j.s.to_numpy(), j.b.to_numpy()
    T = len(a)
    s1, s2 = a.mean() / a.std(ddof=1), b.mean() / b.std(ddof=1)
    rho = np.corrcoef(a, b)[0, 1]
    v = (2 * (1 - rho) + 0.5 * (s1**2 + s2**2 - 2 * s1 * s2 * rho**2)) / T
    z = (s1 - s2) / np.sqrt(v)
    rng = np.random.default_rng(seed)
    A = np.column_stack([a, b])
    d = np.empty(n_boot)
    for k in range(n_boot):
        x = A[stationary_idx(T, T, block, rng)]
        d[k] = x[:, 0].mean() / x[:, 0].std() - x[:, 1].mean() / x[:, 1].std()
    d *= np.sqrt(TD)
    return {"sharpe_s": s1 * np.sqrt(TD), "sharpe_b": s2 * np.sqrt(TD), "diff": (s1 - s2) * np.sqrt(TD),
            "z": float(z), "p_jkm": float(1 - _N.cdf(z)), "p_dif_pos": float((d > 0).mean()),
            "ic95": (float(np.quantile(d, .025)), float(np.quantile(d, .975)))}


# ---------------------------------------------------------------- 6. Reality Check / SPA
def reality_check(D: np.ndarray, *, n_boot: int = 2000, block: float = 20, seed: int = 0) -> dict:
    """White Reality Check and Hansen SPA (consistent).

    D: T × N, daily performance of each strategy RELATIVE to the benchmark. To compare Sharpe, use
    d = r_k / sigma_k − r_bench / sigma_bench (mean > 0 <=> Sharpe above the benchmark's).
    small p = the best of N beats the benchmark beyond what the maximum of N draws would explain."""
    T, N = D.shape
    rng = np.random.default_rng(seed)
    mu = D.mean(axis=0)
    boot = np.empty((n_boot, N))
    for b in range(n_boot):
        boot[b] = D[stationary_idx(T, T, block, rng)].mean(axis=0)
    omega = boot.std(axis=0, ddof=1) * np.sqrt(T)
    omega = np.where(omega > 0, omega, np.inf)
    rc_stat = np.sqrt(T) * mu.max()
    rc_dist = (np.sqrt(T) * (boot - mu)).max(axis=1)
    spa_stat = max(0.0, (np.sqrt(T) * mu / omega).max())
    thr = -np.sqrt(2 * np.log(np.log(T))) * omega / np.sqrt(T)
    g = np.where(mu >= thr, mu, 0.0)                    # Hansen's "consistent" recentering
    spa_dist = np.maximum(0.0, (np.sqrt(T) * (boot - g) / omega).max(axis=1))
    return {"N": N, "T": T, "rc_p": float((rc_dist >= rc_stat).mean()),
            "spa_p": float((spa_dist >= spa_stat).mean()), "k_best": int(mu.argmax())}


# ---------------------------------------------------------------- 7. stability
def rolling_vs(eq: pd.Series, bench: pd.Series, window: int = 3 * TD) -> pd.DataFrame:
    a = (eq / eq.shift(window)) ** (TD / window) - 1
    b = (bench / bench.shift(window)) ** (TD / window) - 1
    df = pd.DataFrame({"strategy": a, "benchmark": b}).dropna()
    return df


REGIMES = {
    "2008 crisis (Oct/07–Mar/09)": ("2007-10-09", "2009-03-09"),
    "2011 correction (May–Oct/11)": ("2011-04-29", "2011-10-03"),
    "2015–16 correction": ("2015-07-20", "2016-02-11"),
    "Q4 2018": ("2018-10-01", "2018-12-24"),
    "Covid (Feb–Mar/20)": ("2020-02-19", "2020-03-23"),
    "2022 bear market": ("2021-11-19", "2022-12-28"),
    "2023–24 bull market": ("2023-01-01", "2024-12-31"),
    "2025 tariffs (Feb–Apr/25)": ("2025-02-19", "2025-04-08"),
}


def regime_table(curves: dict[str, pd.Series]) -> pd.DataFrame:
    rows = {}
    for lab, (a, b) in REGIMES.items():
        r = {}
        for name, eq in curves.items():
            s = eq.loc[a:b]
            r[name] = s.iloc[-1] / s.iloc[0] - 1 if len(s) > 5 and s.index[0] <= pd.Timestamp(a) + pd.Timedelta(days=7) else np.nan
        rows[lab] = r
    return pd.DataFrame(rows).T


# ---------------------------------------------------------------- parameter perturbation
def perturb_overrides(sym, rng, win_pct: float = 0.2, rsi_pts: float = 5, val_pct: float = 0.25) -> dict:
    """Random overrides on every condition of a Symphony: windows ±win_pct,
    RSI thresholds ±rsi_pts, other fixed thresholds ±val_pct."""
    from tbt.composer import _window

    ov = {}
    for c in sym.conditions():
        o = {}
        for side in ("lhs", "rhs"):
            # the window may be in "<side>-window-days" or in "<side>-fn-params" (new Composer format)
            w = c.get(f"{side}-window-days") or _window(c, side)
            if w not in (None, "") and int(w) > 2:
                o[f"{side}-window-days"] = max(2, int(round(int(w) * rng.uniform(1 - win_pct, 1 + win_pct))))
        if c.get("rhs-fixed-value?"):
            v = float(c["rhs-val"])
            v = v + rng.uniform(-rsi_pts, rsi_pts) if c.get("lhs-fn") == "relative-strength-index"                 else v * rng.uniform(1 - val_pct, 1 + val_pct)
            o["rhs-val"] = v
        ov[c["id"]] = o
    return ov
