"""Strategies: each one turns prices into a DataFrame of target weights.

General rules:
- `weights(prices)` returns weights decided at each day's close, using only
  data up to that day. The engine handles the execution delay.
- Columns = assets (QQQ, QLD, TQQQ, SPY, ...) and, optionally, CASH. Whatever is missing
  to sum to 1 stays in cash.
- Indicators are computed on `signal` (QQQ by default) and applied to the traded
  asset (risk_on), which is normally leveraged.

To create a new strategy: subclass Strategy, define `defaults` and implement
`weights`. To prototype without a class, use Rules(entry=..., exit=...) or Custom(fn=...).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from tbt import indicators as ind

LADDER = ("QQQ", "QLD", "TQQQ")  # 1x, 2x, 3x


# ---------------------------------------------------------------- helpers
def state_to_weights(state: pd.Series, risk_on: str, risk_off: str = "CASH") -> pd.DataFrame:
    """0/1 state (or 0..1 fraction) -> weights between risk_on and risk_off."""
    s = state.fillna(0.0).astype(float)
    if risk_on == risk_off:
        return pd.DataFrame({risk_on: pd.Series(1.0, index=s.index)})
    out = pd.DataFrame({risk_on: s})
    if risk_off != "CASH":
        out[risk_off] = 1.0 - s
    return out


def leverage_to_weights(lev: pd.Series, ladder=LADDER) -> pd.DataFrame:
    """Continuous leverage 0..3 -> mix of CASH/QQQ/QLD/TQQQ.

    Interpolates between the two adjacent instruments, e.g. 1.5x = 50% QQQ + 50% QLD.
    """
    lev = lev.fillna(0.0).clip(0, len(ladder))
    out = pd.DataFrame(0.0, index=lev.index, columns=list(ladder))
    lo = np.floor(lev).astype(int)
    frac = lev - lo
    for i, a in enumerate(ladder, start=1):
        # level i gets (1-frac) when lo == i, and frac when lo == i-1
        out[a] = np.where(lo == i, 1 - frac, 0.0) + np.where(lo == i - 1, frac, 0.0)
    return out


# ---------------------------------------------------------------- base
class Strategy:
    defaults: dict = {}

    def __init__(self, **params):
        unknown = set(params) - set(self.defaults)
        if unknown:
            raise TypeError(f"{type(self).__name__}: unknown parameters {unknown}")
        self.p = {**self.defaults, **params}

    @property
    def name(self) -> str:
        diff = {k: v for k, v in self.p.items() if self.defaults.get(k) != v and not callable(v)}
        args = ",".join(f"{k}={v}" for k, v in diff.items())
        return f"{type(self).__name__}({args})"

    def src(self, prices: pd.DataFrame) -> pd.Series:
        return prices[self.p.get("signal", "QQQ")]

    def weights(self, prices: pd.DataFrame) -> pd.DataFrame:  # pragma: no cover
        raise NotImplementedError

    def __repr__(self):
        return self.name


# ---------------------------------------------------------------- strategies
class BuyHold(Strategy):
    defaults = dict(asset="QQQ")

    @property
    def name(self):
        return f"B&H {self.p['asset']}"

    def weights(self, prices):
        return pd.DataFrame({self.p["asset"]: 1.0}, index=prices.index)


class SMARegime(Strategy):
    """Trend filter with hysteresis: enters above MA*(1+enter_band), exits below MA*(1-exit_band)."""

    defaults = dict(signal="QQQ", n=200, kind="sma", enter_band=0.0, exit_band=0.0,
                    risk_on="TQQQ", risk_off="CASH")

    def weights(self, prices):
        p, s = self.p, self.src(prices)
        m = ind.ma(s, p["n"], p["kind"])
        state = ind.hysteresis(s > m * (1 + p["enter_band"]), s < m * (1 - p["exit_band"]))
        return state_to_weights(state, p["risk_on"], p["risk_off"])


class MACross(Strategy):
    """Moving-average crossover: long when the fast average is above the slow one."""

    defaults = dict(signal="QQQ", fast=50, slow=200, kind="sma", risk_on="TQQQ", risk_off="CASH")

    def weights(self, prices):
        p, s = self.p, self.src(prices)
        state = (ind.ma(s, p["fast"], p["kind"]) > ind.ma(s, p["slow"], p["kind"])).astype(float)
        return state_to_weights(state, p["risk_on"], p["risk_off"])


class RSIDipInTrend(Strategy):
    """Mean reversion in an uptrend: buys on an oversold short RSI above the long MA.

    Exits when the RSI goes above `sell`, when the price loses the long MA (if exit_on_trend)
    or after max_hold bars.
    """

    defaults = dict(signal="QQQ", rsi_n=2, buy=10, sell=70, trend_n=200, exit_on_trend=True,
                    max_hold=0, risk_on="TQQQ", risk_off="CASH")

    def weights(self, prices):
        p, s = self.p, self.src(prices)
        r = ind.rsi(s, p["rsi_n"])
        trend = s > ind.sma(s, p["trend_n"]) if p["trend_n"] else pd.Series(True, index=s.index)
        exit_ = r > p["sell"]
        if p["exit_on_trend"]:
            exit_ = exit_ | ~trend
        state = ind.hysteresis((r < p["buy"]) & trend, exit_, p["max_hold"])
        return state_to_weights(state, p["risk_on"], p["risk_off"])


class MACDTrend(Strategy):
    """Long with MACD above the signal line (and, optionally, price above the long MA)."""

    defaults = dict(signal="QQQ", fast=12, slow=26, sig=9, trend_n=200, risk_on="TQQQ", risk_off="CASH")

    def weights(self, prices):
        p, s = self.p, self.src(prices)
        m = ind.macd(s, p["fast"], p["slow"], p["sig"])
        cond = m["macd"] > m["signal"]
        if p["trend_n"]:
            cond &= s > ind.sma(s, p["trend_n"])
        return state_to_weights(cond.astype(float), p["risk_on"], p["risk_off"])


class DonchianBreakout(Strategy):
    """Turtle-style breakout: enters at the n_entry-day high and exits at the n_exit-day low."""

    defaults = dict(signal="QQQ", n_entry=55, n_exit=20, risk_on="TQQQ", risk_off="CASH")

    def weights(self, prices):
        p, s = self.p, self.src(prices)
        enter = s > ind.donchian(s, p["n_entry"])["upper"]
        exit_ = s < ind.donchian(s, p["n_exit"])["lower"]
        return state_to_weights(ind.hysteresis(enter, exit_), p["risk_on"], p["risk_off"])


class LeverageLadder(Strategy):
    """Picks 0x/1x/2x/3x by regime score.

    - Regime (with hysteresis on the long MA): if off, 0x (cash).
    - With the regime on, starts at 1x and adds +1 if fast MA > long MA and +1 if
      realized volatility is below vol_thr.
    - If rsi_hot > 0 and the RSI goes above it, drops one level (minimum 1x).
    """

    defaults = dict(signal="QQQ", long_n=200, fast_n=50, enter_band=0.0, exit_band=0.0,
                    vol_n=20, vol_thr=0.25, rsi_n=10, rsi_hot=0, max_lev=3)

    def weights(self, prices):
        p, s = self.p, self.src(prices)
        m = ind.sma(s, p["long_n"])
        regime = ind.hysteresis(s > m * (1 + p["enter_band"]), s < m * (1 - p["exit_band"]))
        level = 1 + (ind.sma(s, p["fast_n"]) > m).astype(float) \
                  + (ind.realized_vol(s, p["vol_n"]) < p["vol_thr"]).astype(float)
        if p["rsi_hot"]:
            level = (level - (ind.rsi(s, p["rsi_n"]) > p["rsi_hot"]).astype(float)).clip(lower=1)
        level = (level * regime).clip(0, p["max_lev"])
        return leverage_to_weights(level)


class VolTarget(Strategy):
    """Alavancagem = target_vol / vol realizada do QQQ, limitada a max_lev e discretizada em `step`."""

    defaults = dict(signal="QQQ", target_vol=0.25, vol_n=20, max_lev=3.0, step=0.5, trend_n=200)

    def weights(self, prices):
        p, s = self.p, self.src(prices)
        lev = (p["target_vol"] / ind.realized_vol(s, p["vol_n"])).clip(0, p["max_lev"])
        if p["trend_n"]:
            lev = lev * (s > ind.sma(s, p["trend_n"]))
        if p["step"]:
            lev = (lev / p["step"]).round() * p["step"]
        return leverage_to_weights(lev)


class Rules(Strategy):
    """Quick prototyping: entry/exit are prices -> boolean Series functions.

    Exemplo:
        Rules(entry=lambda px: ind.rsi(px.QQQ, 2) < 10,
              exit=lambda px: ind.rsi(px.QQQ, 2) > 70, risk_on="QLD")
    """

    defaults = dict(entry=None, exit=None, max_hold=0, risk_on="TQQQ", risk_off="CASH", label="Rules")

    @property
    def name(self):
        return self.p["label"]

    def weights(self, prices):
        p = self.p
        state = ind.hysteresis(p["entry"](prices), p["exit"](prices), p["max_hold"])
        return state_to_weights(state, p["risk_on"], p["risk_off"])


class Custom(Strategy):
    """fn(prices) -> weights (DataFrame) or leverage (Series 0..3)."""

    defaults = dict(fn=None, label="Custom")

    @property
    def name(self):
        return self.p["label"]

    def weights(self, prices):
        out = self.p["fn"](prices)
        return leverage_to_weights(out) if isinstance(out, pd.Series) else out


class Blend(Strategy):
    """Weighted average of the weights of several strategies (ensemble for robustness)."""

    defaults = dict(strategies=(), mix=None, label="Blend")

    @property
    def name(self):
        return self.p["label"]

    def weights(self, prices):
        strats = list(self.p["strategies"])
        mix = self.p["mix"] or [1 / len(strats)] * len(strats)
        out = None
        for s, m in zip(strats, mix):
            w = s.weights(prices).reindex(prices.index).ffill().fillna(0.0).drop(columns="CASH", errors="ignore") * m
            out = w if out is None else out.add(w, fill_value=0.0)
        return out


STRATEGIES: dict[str, type[Strategy]] = {
    "buy_hold": BuyHold,
    "sma_regime": SMARegime,
    "ma_cross": MACross,
    "rsi_dip": RSIDipInTrend,
    "macd": MACDTrend,
    "donchian": DonchianBreakout,
    "ladder": LeverageLadder,
    "vol_target": VolTarget,
}
