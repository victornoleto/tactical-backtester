"""Performance metrics."""
from __future__ import annotations

import numpy as np
import pandas as pd

TD = 252

# Metrics displayed as percentages in the reports.
PCT_KEYS = {
    "cagr", "vol", "max_dd", "ulcer", "time_in_market", "win_rate", "avg_trade",
    "best_year", "worst_year", "total_return",
}


def drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1


def _longest_dd_days(equity: pd.Series) -> int:
    peak = equity.cummax()
    under = equity < peak
    longest, start = 0, None
    for d, u in under.items():
        if u and start is None:
            start = d
        elif not u and start is not None:
            longest = max(longest, (d - start).days)
            start = None
    if start is not None:
        longest = max(longest, (equity.index[-1] - start).days)
    return longest


def stats(res) -> dict:
    eq, r = res.equity, res.returns.iloc[1:]
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    total = eq.iloc[-1] / eq.iloc[0]
    cagr = total ** (1 / years) - 1 if total > 0 else -1.0
    sd = r.std()
    vol = sd * np.sqrt(TD)
    downside = np.sqrt((r.clip(upper=0) ** 2).mean())
    dd = drawdown(eq)
    max_dd = dd.min()
    ulcer = np.sqrt((dd**2).mean())
    yearly = eq.resample("YE").last().pct_change()
    yearly.iloc[0] = eq.resample("YE").last().iloc[0] / eq.iloc[0] - 1
    tr = res.trades
    closed = tr
    return {
        "cagr": cagr,
        "total_return": total - 1,
        "vol": vol,
        "sharpe": r.mean() / sd * np.sqrt(TD) if sd > 0 else np.nan,
        "sortino": r.mean() / downside * np.sqrt(TD) if downside > 0 else np.nan,
        "max_dd": max_dd,
        "calmar": cagr / abs(max_dd) if max_dd < 0 else np.nan,
        "ulcer": ulcer,
        "upi": cagr / ulcer if ulcer > 0 else np.nan,
        "longest_dd_days": _longest_dd_days(eq),
        "best_year": yearly.max(),
        "worst_year": yearly.min(),
        "time_in_market": float((res.exposure > 1e-12).mean()),
        "avg_exposure": float(res.exposure.mean()),
        "turnover_yr": float(res.turnover.sum() / years),
        "n_trades": int(len(closed)),
        "trades_yr": len(closed) / years,
        "win_rate": float((closed["return"] > 0).mean()) if len(closed) else np.nan,
        "avg_trade": float(closed["return"].mean()) if len(closed) else np.nan,
        "avg_bars": float(closed["bars"].mean()) if len(closed) else np.nan,
        "end_value": float(eq.iloc[-1]),
    }


def annual_returns(equity: pd.Series) -> pd.Series:
    y = equity.resample("YE").last()
    out = y.pct_change()
    out.iloc[0] = y.iloc[0] / equity.iloc[0] - 1
    out.index = out.index.year
    return out
