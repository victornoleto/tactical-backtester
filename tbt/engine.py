"""Target-weight backtest engine (vectorized, close only): meant for RESEARCH.

It models no tax, whole shares, next-day open or commission, and accepts negative weights or weights above 1
without complaint. Every number in REPORT.md comes from `tbt.sim.simulate`, which rejects those inputs. With
continuous weights the two only match if the simulator's `min_change` is ~0 (the 5 p.p. default turns over less).

Execution conventions:
- `weights` is the target allocation DECIDED at the close of day t, using only data up to t.
- delay=1: the order is executed at the close of t itself (MOC approximation), and the
  portfolio starts earning the return of t+1. delay=2 executes at the close of t+1, and
  so on. The return of t is never used for a decision taken at t.
- Whatever is not allocated (1 - sum of weights) stays in CASH, which earns `cash_rate`
  per year.
- Between rebalances the weights drift with prices. With rebalance='on_change' (the
  default), the portfolio is rebalanced only when the target changes; with 'daily', every day; with
  'threshold', also when any weight deviates from the target by more than `threshold` (Composer style).
- The cost is cost_bps per unit of turnover of the risk assets (sum |Δw|).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from tbt.data import LEVERAGE


@dataclass
class Result:
    name: str
    equity: pd.Series            # portfolio value
    returns: pd.Series           # daily returns (net of cost)
    weights: pd.DataFrame        # weights held after the rebalance at each close
    turnover: pd.Series          # turnover executed on each day
    exposure: pd.Series          # leveraged exposure (e.g. 100% TQQQ = 3.0)
    trades: pd.DataFrame         # episodes in position (exposure > 0)
    params: dict = field(default_factory=dict)

    def stats(self) -> dict:
        from tbt.metrics import stats

        return stats(self)


def _trades(dates: pd.DatetimeIndex, eq: np.ndarray, expo: np.ndarray) -> pd.DataFrame:
    rows = []
    inpos = expo > 1e-12
    i, n = 0, len(expo)
    while i < n:
        if inpos[i]:
            j = i
            while j + 1 < n and inpos[j + 1]:
                j += 1
            exit_idx = min(j + 1, n - 1)   # position closed at the close of j+1
            open_ = j + 1 >= n
            # Equity before entry: entry happens at the close of i (cost already in eq[i]).
            base = eq[i - 1] if i > 0 else eq[i]
            rows.append(
                {
                    "entry": dates[i],
                    "exit": dates[exit_idx],
                    "days": int((dates[exit_idx] - dates[i]).days),
                    "bars": exit_idx - i,
                    "return": eq[exit_idx] / base - 1,
                    "avg_exposure": float(expo[i : j + 1].mean()),
                    "open": open_,
                }
            )
            i = j + 1
        else:
            i += 1
    cols = ["entry", "exit", "days", "bars", "return", "avg_exposure", "open"]
    return pd.DataFrame(rows, columns=cols)


def backtest(
    prices: pd.DataFrame,
    weights: pd.DataFrame,
    *,
    start=None,
    end=None,
    cost_bps: float = 5.0,
    cash_rate: float = 0.0,
    delay: int = 1,
    rebalance: str = "on_change",
    threshold: float = 0.01,
    initial: float = 10_000.0,
    name: str = "strategy",
    params: dict | None = None,
    tol: float = 1e-9,
) -> Result:
    if delay < 1:
        raise ValueError("delay must be >= 1 (delay=0 would be look-ahead)")
    w = weights.reindex(prices.index).ffill().fillna(0.0)
    assets = [c for c in w.columns if c != "CASH"]
    missing = set(assets) - set(prices.columns)
    if missing:
        raise KeyError(f"assets without prices: {missing}")
    w = w[assets]
    if delay > 1:
        w = w.shift(delay - 1).fillna(0.0)

    px = prices[assets].loc[start:end]
    w = w.loc[px.index]
    if len(px) < 2:
        raise ValueError("period too short")

    R = px.pct_change().fillna(0.0).to_numpy()
    W = w.to_numpy(float)
    n, k = W.shape
    cd = (1 + cash_rate) ** (1 / 252) - 1
    cost = cost_bps / 1e4
    daily = rebalance == "daily"

    # days on which the target changes (precomputed to keep the loop fast)
    change = np.ones(n, bool)
    change[1:] = (np.abs(np.diff(W, axis=0)) > tol).any(axis=1)
    if daily:
        change[:] = True
    band = threshold if rebalance == "threshold" else 0.0

    held = np.zeros(k)
    eq_v = initial
    EQ = np.empty(n)
    H = np.empty((n, k))
    TO = np.zeros(n)
    for t in range(n):
        if t > 0:
            r = R[t]
            g = 1.0 + held @ r + (1.0 - held.sum()) * cd
            if g > 0:
                held = held * (1.0 + r) / g
            else:  # portfolio wiped out
                held = np.zeros(k)
            eq_v *= max(g, 0.0)
        if change[t] or (band and np.abs(held - W[t]).max() > band):
            tgt = W[t]
            to = np.abs(tgt - held).sum()
            if to > tol:
                eq_v *= 1.0 - cost * to
                TO[t] = to
            held = tgt.copy()
        EQ[t] = eq_v
        H[t] = held

    idx = px.index
    equity = pd.Series(EQ, idx, name=name)
    rets = equity.pct_change().fillna(0.0)
    lev = np.array([LEVERAGE.get(a, 1.0) for a in assets])
    expo = H @ lev
    hw = pd.DataFrame(H, idx, assets)
    hw["CASH"] = 1.0 - hw.sum(axis=1)
    return Result(
        name=name,
        equity=equity,
        returns=rets,
        weights=hw,
        turnover=pd.Series(TO, idx),
        exposure=pd.Series(expo, idx),
        trades=_trades(idx, EQ, expo),
        params=params or {},
    )


def run(strategy, prices: pd.DataFrame, **kw) -> Result:
    """Shortcut: generates the weights with the full history (without losing warm-up) and runs the backtest."""
    kw.setdefault("name", strategy.name)
    kw.setdefault("params", dict(strategy.p))
    return backtest(prices, strategy.weights(prices), **kw)
