"""Optimization and validation: grid search, in/out-of-sample split, walk-forward and sensitivity."""
from __future__ import annotations

import itertools
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from tbt.engine import Result, backtest, run

_PRICES: pd.DataFrame | None = None


def _init(prices):
    global _PRICES
    _PRICES = prices


def _eval(job):
    cls, params, windows, bt_kw = job
    strat = cls(**params)
    w = strat.weights(_PRICES)
    rows = []
    for tag, (start, end) in windows.items():
        try:
            s = backtest(_PRICES, w, start=start, end=end, **bt_kw).stats()
        except ValueError:
            s = {}
        rows.append({**params, "window": tag, **s})
    return rows


def expand_grid(grid: dict) -> list[dict]:
    keys = list(grid)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(grid[k] for k in keys))]


def _run_jobs(cls, grid, prices, windows, n_jobs, bt_kw):
    jobs = [(cls, p, windows, bt_kw) for p in expand_grid(grid)]
    if n_jobs == 1 or len(jobs) < 8:
        _init(prices)
        out = [r for j in jobs for r in _eval(j)]
    else:
        n_jobs = n_jobs if n_jobs > 0 else os.cpu_count()
        with ProcessPoolExecutor(n_jobs, initializer=_init, initargs=(prices,)) as ex:
            out = [r for rows in ex.map(_eval, jobs, chunksize=max(1, len(jobs) // (4 * n_jobs))) for r in rows]
    return pd.DataFrame(out)


def grid_search(cls, grid: dict, prices: pd.DataFrame, *, start=None, end=None,
                sort: str = "calmar", n_jobs: int = -1, **bt_kw) -> pd.DataFrame:
    """Tests every combination of `grid` over [start, end] and sorts by `sort` (descending)."""
    df = _run_jobs(cls, grid, prices, {"all": (start, end)}, n_jobs, bt_kw)
    return df.drop(columns="window").sort_values(sort, ascending=False, ignore_index=True)


def split_test(cls, grid: dict, prices: pd.DataFrame, *, split="2010-12-31",
               sort: str = "calmar", n_jobs: int = -1, **bt_kw) -> pd.DataFrame:
    """Evaluates each combination in-sample (up to split) and out-of-sample (after the split).

    Returns one row per combination with the _is and _oos metrics, sorted by the
    in-sample metric. `df.attrs['rank_corr']` holds the Spearman correlation between the IS and
    OOS ranks: near 0 (or negative) is a sign of overfitting.
    """
    split = pd.Timestamp(split)
    windows = {"is": (None, split), "oos": (split + pd.Timedelta(days=1), None)}
    df = _run_jobs(cls, grid, prices, windows, n_jobs, bt_kw)
    pcols = list(grid)
    wide = df.pivot_table(index=pcols, columns="window", aggfunc="first")
    wide.columns = [f"{m}_{w}" for m, w in wide.columns]
    wide = wide.reset_index().sort_values(f"{sort}_is", ascending=False, ignore_index=True)
    wide.attrs["rank_corr"] = wide[f"{sort}_is"].rank().corr(wide[f"{sort}_oos"].rank())
    return wide


def walk_forward(cls, grid: dict, prices: pd.DataFrame, *, train_years: int = 10, test_years: int = 2,
                 first_test=None, anchored: bool = False, sort: str = "calmar", n_jobs: int = -1,
                 **bt_kw) -> tuple[Result, pd.DataFrame]:
    """Re-optimizes on the training window and applies the best parameters to the next window.

    Returns (stitched out-of-sample result, table of the parameters chosen per window).
    """
    idx = prices.index
    ts = pd.Timestamp(first_test) if first_test else idx[0] + pd.DateOffset(years=train_years)
    pieces, choices = [], []
    # Builds all windows and evaluates the whole grid in a single pass (one process pool).
    spans = []
    while ts <= idx[-1]:
        te = ts + pd.DateOffset(years=test_years) - pd.Timedelta(days=1)
        tr_start = max(idx[0], ts - pd.DateOffset(years=train_years)) if not anchored else idx[0]
        spans.append((tr_start, ts, te))
        ts = te + pd.Timedelta(days=1)
    windows = {str(i): (a, b - pd.Timedelta(days=1)) for i, (a, b, _) in enumerate(spans)}
    allres = _run_jobs(cls, grid, prices, windows, n_jobs, bt_kw)
    for i, (tr_start, ts, te) in enumerate(spans):
        gs = allres[allres["window"] == str(i)].sort_values(sort, ascending=False)
        top = gs.iloc[0]
        best = {k: _py(top[k]) for k in grid}
        w = cls(**best).weights(prices).reindex(idx).ffill().fillna(0.0).loc[ts:te]
        pieces.append(w)
        choices.append({"train_start": tr_start.date(), "test_start": ts.date(), "test_end": te.date(),
                        **best, f"{sort}_train": top[sort]})
    W = pd.concat(pieces).fillna(0.0)
    W = W[~W.index.duplicated()]
    res = backtest(prices, W, start=W.index[0], name=f"WF {cls.__name__}", **bt_kw)
    return res, pd.DataFrame(choices)


def sensitivity(strategy, prices: pd.DataFrame, *, costs=(0, 5, 10, 20), delays=(1, 2, 3),
                start=None, end=None, metrics=("cagr", "max_dd", "sharpe", "calmar")) -> pd.DataFrame:
    """Robustness to transaction costs and execution delay."""
    rows = []
    for c in costs:
        for d in delays:
            s = run(strategy, prices, cost_bps=c, delay=d, start=start, end=end).stats()
            rows.append({"cost_bps": c, "delay": d, **{m: s[m] for m in metrics}})
    return pd.DataFrame(rows)


def _py(v):
    """Converts numpy scalars back to Python types (int stays int)."""
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v
