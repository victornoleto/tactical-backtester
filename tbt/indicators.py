"""Technical indicators as pure functions over pd.Series (closing price).

The available data only has closes (no high/low/volume), so indicators that
normally use high/low (ATR, Stochastic, Williams %R, Donchian) are computed with
the close itself. This is noted in the names/docstrings.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


# ---------------------------------------------------------------- moving averages
def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def wma(s: pd.Series, n: int) -> pd.Series:
    w = np.arange(1, n + 1, dtype=float)
    return s.rolling(n, min_periods=n).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)


def hma(s: pd.Series, n: int) -> pd.Series:
    """Hull Moving Average."""
    half = max(int(n / 2), 1)
    root = max(int(np.sqrt(n)), 1)
    return wma(2 * wma(s, half) - wma(s, n), root)


def kama(s: pd.Series, n: int = 10, fast: int = 2, slow: int = 30) -> pd.Series:
    """Kaufman Adaptive Moving Average."""
    change = (s - s.shift(n)).abs()
    volatility = s.diff().abs().rolling(n).sum()
    er = (change / volatility).fillna(0.0)
    sc = (er * (2 / (fast + 1) - 2 / (slow + 1)) + 2 / (slow + 1)) ** 2
    x, c = s.to_numpy(), sc.to_numpy()
    out = np.full(len(x), np.nan)
    if len(x) > n:
        out[n] = x[n]
        for i in range(n + 1, len(x)):
            out[i] = out[i - 1] + c[i] * (x[i] - out[i - 1])
    return pd.Series(out, index=s.index)


def ma(s: pd.Series, n: int, kind: str = "sma") -> pd.Series:
    """Dispatches by average type: sma, ema, wma, hma, kama."""
    return {"sma": sma, "ema": ema, "wma": wma, "hma": hma, "kama": kama}[kind](s, n)


# ---------------------------------------------------------------- oscillators
def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """RSI with Wilder smoothing."""
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / dn
    out = 100 - 100 / (1 + rs)
    return out.where(dn != 0, 100.0).where(up.notna())


def cmo(s: pd.Series, n: int = 14) -> pd.Series:
    """Chande Momentum Oscillator (-100..100)."""
    d = s.diff()
    up = d.clip(lower=0).rolling(n).sum()
    dn = (-d.clip(upper=0)).rolling(n).sum()
    return 100 * (up - dn) / (up + dn)


def macd(s: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(s, fast) - ema(s, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def ppo(s: pd.Series, fast: int = 12, slow: int = 26) -> pd.Series:
    """Percentage Price Oscillator (%)."""
    return 100 * (ema(s, fast) / ema(s, slow) - 1)


def trix(s: pd.Series, n: int = 15) -> pd.Series:
    e3 = ema(ema(ema(s, n), n), n)
    return 100 * e3.pct_change()


def stoch_close(s: pd.Series, n: int = 14, smooth: int = 3) -> pd.DataFrame:
    """Stochastic computed with closes only (%K, %D)."""
    lo, hi = s.rolling(n).min(), s.rolling(n).max()
    k = 100 * (s - lo) / (hi - lo)
    return pd.DataFrame({"k": k, "d": k.rolling(smooth).mean()})


def williams_r(s: pd.Series, n: int = 14) -> pd.Series:
    """Williams %R with closes (-100..0)."""
    lo, hi = s.rolling(n).min(), s.rolling(n).max()
    return -100 * (hi - s) / (hi - lo)


def roc(s: pd.Series, n: int = 20) -> pd.Series:
    """Rate of change (fraction)."""
    return s / s.shift(n) - 1


def momentum(s: pd.Series, n: int = 252, skip: int = 21) -> pd.Series:
    """Classic 12-1 momentum: return from t-n to t-skip."""
    return s.shift(skip) / s.shift(n) - 1


def zscore(s: pd.Series, n: int = 20) -> pd.Series:
    return (s - s.rolling(n).mean()) / s.rolling(n).std()


# ---------------------------------------------------------------- bands / channels
def bollinger(s: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(s, n)
    sd = s.rolling(n).std()
    up, lo = mid + k * sd, mid - k * sd
    return pd.DataFrame(
        {"mid": mid, "upper": up, "lower": lo, "pctb": (s - lo) / (up - lo), "width": (up - lo) / mid}
    )


def donchian(s: pd.Series, n: int = 20) -> pd.DataFrame:
    """Donchian channel with closes, over the n PREVIOUS bars (not including today)."""
    up = s.rolling(n).max().shift(1)
    lo = s.rolling(n).min().shift(1)
    return pd.DataFrame({"upper": up, "lower": lo, "mid": (up + lo) / 2})


def keltner_close(s: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = ema(s, n)
    a = atr_close(s, n)
    return pd.DataFrame({"mid": mid, "upper": mid + k * a, "lower": mid - k * a})


# ---------------------------------------------------------------- volatility / risk
def realized_vol(s: pd.Series, n: int = 20) -> pd.Series:
    """Annualized realized volatility of daily returns."""
    return s.pct_change().rolling(n).std() * np.sqrt(TRADING_DAYS)


def ewm_vol(s: pd.Series, n: int = 20) -> pd.Series:
    return s.pct_change().ewm(span=n, adjust=False, min_periods=n).std() * np.sqrt(TRADING_DAYS)


def atr_close(s: pd.Series, n: int = 14) -> pd.Series:
    """Approximate ATR: Wilder average of |daily change| of the close."""
    return s.diff().abs().ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def drawdown_from_high(s: pd.Series, n: int | None = None) -> pd.Series:
    """Distance (negative fraction) from the high; n=None uses the all-time high."""
    hi = s.cummax() if n is None else s.rolling(n, min_periods=1).max()
    return s / hi - 1


# ---------------------------------------------------------------- trend
def slope(s: pd.Series, n: int = 20) -> pd.Series:
    """Slope of the linear regression of log(price) over n bars, annualized."""
    y = np.log(s)
    x = np.arange(n, dtype=float)
    xm = x - x.mean()
    denom = (xm**2).sum()
    b = y.rolling(n).apply(lambda v: np.dot(xm, v) / denom, raw=True)
    return b * TRADING_DAYS


def pct_from_ma(s: pd.Series, n: int = 200, kind: str = "sma") -> pd.Series:
    return s / ma(s, n, kind) - 1


# ---------------------------------------------------------------- signals / logic
def crossover(a: pd.Series, b: pd.Series | float) -> pd.Series:
    """True on the day a crosses above b."""
    b = b if isinstance(b, pd.Series) else pd.Series(b, index=a.index)
    return (a > b) & (a.shift(1) <= b.shift(1))


def crossunder(a: pd.Series, b: pd.Series | float) -> pd.Series:
    b = b if isinstance(b, pd.Series) else pd.Series(b, index=a.index)
    return (a < b) & (a.shift(1) >= b.shift(1))


def hysteresis(enter: pd.Series, exit: pd.Series, max_hold: int = 0) -> pd.Series:
    """0/1 state machine: enters when `enter`, exits when `exit`.

    If both are True on the same day, the exit takes priority (or it does not enter).
    max_hold > 0 forces the exit after that many bars in position.
    """
    en = enter.fillna(False).to_numpy(bool)
    ex = exit.fillna(False).to_numpy(bool)
    out = np.zeros(len(en))
    pos, held = 0, 0
    for i in range(len(en)):
        if pos:
            held += 1
            if ex[i] or (max_hold and held >= max_hold):
                pos, held = 0, 0
        elif en[i] and not ex[i]:
            pos, held = 1, 0
        out[i] = pos
    return pd.Series(out, index=enter.index)
