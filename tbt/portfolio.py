"""Total portfolio = long-term core portfolio (buy & hold) + a tactical strategy sleeve.

A single account and a single taxpayer: the 15% tax applies to the sum of the result realized in the year
by both sides (the strategy's orders and the sales made to rebalance the sleeve).

Model (share-based, like tbt.sim):
- Core: bought on the first day at the given weights and never rebalanced internally ("no turnover").
- Sleeve: follows the strategy's target weights, with the same rules as tbt.sim (exec, min_change, cost).
- Rebalancing between the two sides (`policy`):
    "never"  : never; each side follows its own path;
    "annual" : on the first trading day of each year the sleeve goes back to the target;
    "band"   : when the sleeve moves away from the target by more than `band` (in p.p. of the total portfolio).
    "annual_band" : both rules together (back to target in January and whenever it leaves the band);
    "annual_tol"  : looks only in January and only acts if the sleeve is outside the band.
  The side that went up is sold pro rata (which realizes gains and generates tax) and the other is bought pro rata:
  the core in the proportion it is in, the sleeve in the proportion of the positions it holds that day.
  The rebalancing is decided and executed at the close.
- Tax: paid on the first trading day of the following year. Each side pays the share of the tax proportional to its
  realized profit (if one side had a loss in the year, it reduces the total tax and the other pays the rest).
- `liquidation_after_tax`: sells everything on the last day and pays the pending tax and the tax on the unrealized gain.
- Contributions (`contrib` > 0): on the first trading day of each month new money comes in, at the close.
    contrib_mode="split"  : always divided in the target proportion (sleeve / core);
    contrib_mode="target" : goes first to the side that is below target (rebalances without selling).
  The core receives the contribution at its target weights; the sleeve, in the proportion of the day's positions. With contributions,
  the statistics use the unit (time-weighted return) and `irr_liq` is the investor's internal rate of
  return, liquidated at the end.

With sleeve=0 the result is the core's buy & hold; with sleeve=1 it is that of tbt.sim.simulate (there are tests).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

TD = 252


class _Book:
    """One side of the account: positions, average cost and cash."""

    def __init__(self, k: int, cost: float, cash: float, realized: dict):
        self.sh = np.zeros(k)
        self.avg = np.zeros(k)
        self.cash = cash
        self.cost = cost
        self.realized = realized      # {year: realized result of this side}
        self.orders = 0
        self.traded = 0.0

    def value(self, px) -> float:
        return self.cash + float((self.sh * px).sum())

    def sell(self, j, qty, px, year):
        fee = qty * px * self.cost
        pnl = qty * (px - self.avg[j]) - fee
        self.cash += qty * px - fee
        self.sh[j] -= qty
        if self.sh[j] < 1e-12:
            self.sh[j] = 0.0
            self.avg[j] = 0.0
        self.realized[year] = self.realized.get(year, 0.0) + pnl
        self.orders += 1
        self.traded += qty * px

    def buy(self, j, qty, px):
        fee = qty * px * self.cost
        self.avg[j] = (self.avg[j] * self.sh[j] + qty * px + fee) / (self.sh[j] + qty)
        self.sh[j] += qty
        self.cash -= qty * px + fee
        self.orders += 1
        self.traded += qty * px

    def rebalance_to(self, tgt, px, year) -> bool:
        """Same calculation as tbt.sim: target over this side's equity, net of the estimated fee."""
        ok = np.isfinite(px) & (px > 0)
        pxs = np.where(ok, px, 0.0)
        val = self.sh * pxs
        eq = self.cash + val.sum()
        tv = np.where(ok, tgt * eq, val)
        est_fee = np.abs(tv - val).sum() * self.cost
        tv = np.where(ok, tgt * (eq - est_fee), val)
        delta = tv - val
        traded = False
        for j in np.where(delta < -1e-8)[0]:
            self.sell(j, min(self.sh[j], -delta[j] / px[j]), px[j], year)
            traded = True
        for j in np.where(delta > 1e-8)[0]:
            self.buy(j, delta[j] / px[j], px[j])
            traded = True
        return traded

    def raise_cash(self, amount, px, year):
        """Sells pro rata until cash covers `amount` (to pay tax or transfer)."""
        if self.cash >= amount:
            return
        val = self.sh * px
        tot = val.sum()
        if tot <= 0:
            return
        need = (amount - self.cash) / (1 - self.cost)
        for j in np.where(val > 0)[0]:
            self.sell(j, min(self.sh[j], need * val[j] / tot / px[j]), px[j], year)

    def take_out(self, amount, px, year) -> float:
        """Takes `amount` out of this side, reducing cash and positions in the same proportion. Returns the amount withdrawn."""
        tot = self.value(px)
        if tot <= 0 or amount <= 0:
            return 0.0
        frac = min(1.0, amount / tot)
        out = self.cash * frac
        self.cash -= out
        for j in np.where(self.sh > 0)[0]:
            q = self.sh[j] * frac
            before = self.cash
            self.sell(j, q, px[j], year)
            out += self.cash - before
            self.cash = before
        return out

    def put_in(self, amount, px, weights=None):
        """Puts `amount` into this side. weights=None: in the current proportion (cash included)."""
        if amount <= 0:
            return
        if weights is None:
            val = self.sh * px
            tot = self.cash + val.sum()
            weights = val / tot if tot > 0 else np.zeros_like(val)
        self.cash += amount
        for j in np.where(np.asarray(weights) > 1e-12)[0]:
            v = amount * weights[j] / (1 + self.cost)
            if np.isfinite(px[j]) and px[j] > 0:
                self.buy(j, v / px[j], px[j])


@dataclass
class PortRun:
    equity: pd.Series            # total portfolio
    sleeve: pd.Series            # sleeve value
    core: pd.Series              # long-term core value
    taxes: pd.DataFrame          # per year: realized (sleeve, core), tax
    liquidation_after_tax: float
    rebalances: int              # number of rebalances between sleeve and core
    orders: int
    transferred: float           # total value moved between the sides
    flows: pd.Series | None = None   # contributions (enter at the day's close)

    @property
    def unit(self) -> pd.Series:
        """Unit: curve without the effect of contributions (time-weighted return)."""
        if self.flows is None or not (self.flows != 0).any():
            return self.equity
        r = (self.equity - self.flows) / self.equity.shift(1) - 1
        r.iloc[0] = 0.0
        return (1 + r).cumprod()

    @property
    def contributed(self) -> float:
        return float(self.equity.iloc[0] + (self.flows.sum() if self.flows is not None else 0.0))


@dataclass
class PortResult:
    name: str
    gross: PortRun
    net: PortRun
    params: dict = field(default_factory=dict)

    def stats(self, which: str = "net", rf: pd.Series | None = None) -> dict:
        run = self.gross if which == "gross" else self.net
        s = curve_stats(run.unit, rf)
        yrs = (run.equity.index[-1] - run.equity.index[0]).days / 365.25
        has_flows = run.flows is not None and (run.flows != 0).any()
        s["irr_liq"] = irr(run.equity.iloc[0], run.flows, run.liquidation_after_tax) if has_flows else np.nan
        # without contributions: liquidated CAGR; with contributions only the IRR makes sense as the investor's return
        s["cagr_liq"] = s["irr_liq"] if has_flows else (run.liquidation_after_tax / run.equity.iloc[0]) ** (1 / yrs) - 1
        s["contributed"] = run.contributed
        s["final_liq"] = float(run.liquidation_after_tax)
        s["rebalances_yr"] = run.rebalances / yrs
        s["orders_yr"] = run.orders / yrs
        s["sleeve_final"] = float(run.sleeve.iloc[-1] / run.equity.iloc[-1])
        s["sleeve_max"] = float((run.sleeve / run.equity).max())
        s["tax_paid"] = float(run.taxes["tax"].sum()) if len(run.taxes) else 0.0
        return s


def irr(initial: float, flows: pd.Series, final: float) -> float:
    """Annual internal rate of return: -initial at t0, -contributions on their dates, +final on the last day."""
    t = (flows.index - flows.index[0]).days.to_numpy() / 365.25
    cf = -flows.to_numpy(float).copy()
    cf[0] -= initial
    cf[-1] += final

    def npv(r):
        return float((cf / (1 + r) ** t).sum())

    lo, hi = -0.95, 5.0
    if npv(lo) * npv(hi) > 0:
        return np.nan
    for _ in range(100):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def curve_stats(eq: pd.Series, rf: pd.Series | None = None) -> dict:
    """CAGR, vol, Sharpe and Sortino (in excess of rf, if given), max DD, worst year, Ulcer and recovery."""
    r = eq.pct_change().iloc[1:]
    x = r - rf.reindex(r.index).fillna(0.0) if rf is not None else r
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    dd = eq / eq.cummax() - 1
    under = dd < 0
    grp = (~under).cumsum()[under]
    longest = 0
    if len(grp):
        for _, g in grp.groupby(grp):
            longest = max(longest, (g.index[-1] - g.index[0]).days)
    yearly = eq.resample("YE").last().pct_change()
    yearly.iloc[0] = eq.resample("YE").last().iloc[0] / eq.iloc[0] - 1
    down = np.sqrt((x.clip(upper=0) ** 2).mean())
    return {"cagr": (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1, "vol": r.std() * np.sqrt(TD),
            "sharpe": x.mean() / x.std() * np.sqrt(TD) if x.std() > 0 else np.nan,
            "sortino": x.mean() / down * np.sqrt(TD) if down > 0 else np.nan,
            "max_dd": float(dd.min()), "worst_year": float(yearly.min()), "ulcer": float(np.sqrt((dd**2).mean())),
            "recovery_days": int(longest)}


def _run(W, O, C, Oc, Cc, dates, core_w, *, sleeve, policy, band, exec_mode, cost, tax_rate, initial,
         min_change, contrib=0.0, contrib_mode="split") -> PortRun:
    n, k = W.shape
    years = dates.year.to_numpy()
    months = dates.month.to_numpy()
    FL = np.zeros(n)
    EX = np.where(np.isfinite(O) & (O > 0), O, C) if exec_mode == "next_open" else C
    EXc = np.where(np.isfinite(Oc) & (Oc > 0), Oc, Cc) if exec_mode == "next_open" else Cc
    real_s: dict = {}
    real_c: dict = {}
    S = _Book(k, cost, initial * sleeve, real_s)
    K = _Book(len(core_w), cost, initial * (1 - sleeve), real_c)
    core_w = np.asarray(core_w, float)
    tax_rows = []
    EQ, SV, KV = np.empty(n), np.empty(n), np.empty(n)
    rebalances = 0
    transferred = 0.0
    last = None
    pending = None

    def mark(i):
        nonlocal last
        if last is None or (k and np.abs(W[i] - last).max() > min_change):
            last = W[i]
            return True
        return False

    for i in range(n):
        y = int(years[i])
        # 1. Tax of the previous year, on the first trading day of the year
        if i > 0 and years[i] != years[i - 1] and tax_rate > 0:
            py = int(years[i - 1])
            gs, gc = real_s.get(py, 0.0), real_c.get(py, 0.0)
            tax = tax_rate * max(0.0, gs + gc)
            tax_rows.append({"year": py, "realized_sleeve": gs, "realized_core": gc, "tax": tax})
            if tax > 0:
                ps, pc = max(gs, 0.0), max(gc, 0.0)
                ts = tax * ps / (ps + pc)
                for book, t, px in ((S, ts, np.nan_to_num(EX[i])), (K, tax - ts, np.nan_to_num(EXc[i]))):
                    if t > 0:
                        t = min(t, book.value(px) * (1 - cost))
                        book.raise_cash(t, px, y)
                        book.cash -= t
        # 2. strategy orders (inside the sleeve)
        if sleeve > 0:
            if exec_mode == "next_open":
                tgt, do = pending if pending is not None else (None, False)
            else:
                tgt, do = W[i], mark(i)
            if tgt is not None and do:
                S.rebalance_to(tgt, EX[i], y)
            if exec_mode == "next_open":
                pending = (W[i], mark(i))
        # initial purchase of the long-term core (at the close of day 1)
        if i == 0 and sleeve < 1:
            K.put_in(0.0, Cc[0])
            amount, K.cash = K.cash, 0.0
            K.put_in(amount, np.nan_to_num(Cc[0]), core_w)
        cl, clc = np.nan_to_num(C[i]), np.nan_to_num(Cc[i])
        # monthly contribution (at the close of the first trading day of the month)
        if contrib > 0 and i > 0 and months[i] != months[i - 1]:
            sv, kv = S.value(cl), K.value(clc)
            if sleeve <= 0:
                a_s = 0.0
            elif sleeve >= 1:
                a_s = contrib
            elif contrib_mode == "split":
                a_s = contrib * sleeve
            else:
                a_s = float(min(contrib, max(0.0, sleeve * (sv + kv + contrib) - sv)))
            S.put_in(a_s, cl)
            K.put_in(contrib - a_s, clc, core_w)
            FL[i] = contrib
        # 3. rebalancing between sleeve and core (at the close)
        if 0 < sleeve < 1 and i > 0 and policy != "never":
            sv, kv = S.value(cl), K.value(clc)
            tot = sv + kv
            new_year = years[i] != years[i - 1]
            out = tot > 0 and abs(sv / tot - sleeve) > band
            trig = (policy in ("annual", "annual_band") and new_year) or (policy in ("band", "annual_band") and out) \
                or (policy == "annual_tol" and new_year and out)
            if trig and tot > 0:
                x = sv - sleeve * tot
                if x > 0:
                    K.put_in(S.take_out(x, cl, y), clc)
                else:
                    S.put_in(K.take_out(-x, clc, y), cl)
                rebalances += 1
                transferred += abs(x)
        SV[i], KV[i] = S.value(cl), K.value(clc)
        EQ[i] = SV[i] + KV[i]

    ly = int(years[-1])
    cl, clc = np.nan_to_num(C[-1]), np.nan_to_num(Cc[-1])
    unreal = float((S.sh * (cl * (1 - cost) - S.avg)).sum() + (K.sh * (clc * (1 - cost) - K.avg)).sum())
    fee = float(((S.sh * cl).sum() + (K.sh * clc).sum()) * cost)
    gain = real_s.get(ly, 0.0) + real_c.get(ly, 0.0) + unreal
    liq = EQ[-1] - fee - tax_rate * max(0.0, gain)
    tax_rows.append({"year": ly, "realized_sleeve": real_s.get(ly, 0.0), "realized_core": real_c.get(ly, 0.0),
                     "tax": tax_rate * max(0.0, real_s.get(ly, 0.0) + real_c.get(ly, 0.0)), "pending": True})
    return PortRun(pd.Series(EQ, dates), pd.Series(SV, dates), pd.Series(KV, dates), pd.DataFrame(tax_rows), liq,
                   rebalances, S.orders + K.orders, transferred, pd.Series(FL, dates))


def simulate_core_sleeve(weights: pd.DataFrame, opens: pd.DataFrame, closes: pd.DataFrame, core: dict, *,
                         sleeve: float, policy: str = "never", band: float = 0.05, exec: str = "next_open",
                         cost_bps: float = 5.0, tax_rate: float = 0.15, initial: float = 100_000.0,
                         min_change: float = 0.05, start=None, end=None, with_gross: bool = True,
                         name: str = "portfolio", contrib: float = 0.0, contrib_mode: str = "split") -> PortResult:
    """weights: target weights of the strategy (sum up to 1 INSIDE the sleeve). core: {ticker: initial weight} of the
    long-term core portfolio. opens/closes must have the tickers of both sides."""
    if policy not in ("never", "annual", "band", "annual_band", "annual_tol"):
        raise ValueError("policy must be never, annual, band, annual_band or annual_tol")
    if contrib_mode not in ("split", "target"):
        raise ValueError("contrib_mode must be split or target")
    tk = [c for c in weights.columns if c != "CASH" and (weights[c] != 0).any()]
    ck = list(core)
    idx = closes.loc[start:end].index
    W = weights.reindex(closes.index).ffill().fillna(0.0)[tk].loc[idx].to_numpy(float)
    cw = np.array([core[t] for t in ck], float)
    cw = cw / cw.sum()
    args = (W, opens[tk].loc[idx].to_numpy(float), closes[tk].loc[idx].to_numpy(float),
            opens[ck].loc[idx].to_numpy(float), closes[ck].loc[idx].to_numpy(float), idx, cw)
    kw = dict(sleeve=sleeve, policy=policy, band=band, exec_mode=exec, cost=cost_bps / 1e4, initial=initial,
              min_change=min_change, contrib=contrib, contrib_mode=contrib_mode)
    net = _run(*args, tax_rate=tax_rate, **kw)
    gross = _run(*args, tax_rate=0.0, **kw) if with_gross else net
    return PortResult(name, gross, net, {"sleeve": sleeve, "policy": policy, "band": band, "exec": exec, "core": core})


# ---------------------------------------------------------------- risk analysis
def risk_split(r_core: pd.Series, r_sleeve: pd.Series, f: float) -> dict:
    """Contribution of the sleeve to the risk of a portfolio (1−f) core + f strategy, fixed weights."""
    j = pd.concat([r_core, r_sleeve], axis=1, keys=["c", "s"]).dropna()
    cov = j.cov().to_numpy()
    w = np.array([1 - f, f])
    var = float(w @ cov @ w)
    mrc = cov @ w
    down = j[j.c < 0]
    worst = j[j.c <= j.c.quantile(0.05)]
    return {"corr": float(j.c.corr(j.s)), "corr_down": float(down.c.corr(down.s)),
            "corr_worst5": float(worst.c.corr(worst.s)),
            "beta": float(cov[0, 1] / cov[0, 0]), "risk_share": float(w[1] * mrc[1] / var) if var > 0 else np.nan,
            "vol": float(np.sqrt(var * TD))}


def joint_bootstrap(r_core: pd.Series, r_sleeve: pd.Series, *, fractions=(0.0, 0.1, 0.2, 0.3), policy: str = "annual",
                    band: float = 0.05, years: int = 10, n_paths: int = 2000, mean_block: float = 20,
                    tax: float = 0.15, seed: int = 0) -> pd.DataFrame:
    """Monte Carlo of the total portfolio: block-resamples the daily returns of the core and the strategy
    TOGETHER (preserves the correlation, including in drawdowns) and rebuilds the portfolio with the rebalancing rule.

    r_core: gross returns of the buy & hold core (no turnover, pays no tax along the way).
    r_sleeve: strategy returns already net of its annual tax.
    Tax along the way: when the rebalancing sells the core, the proportional gain pays `tax` right away.
    At the end everything is liquidated and the core's accumulated gain pays `tax` (with and without the sleeve). Left out is the
    unrealized gain inside the sleeve when it is sold to rebalance (small for strategies
    that turn over the whole position several times a year; it is measured in the historical simulation)."""
    from tbt.robust import stationary_idx

    rng = np.random.default_rng(seed)
    R = pd.concat([r_core, r_sleeve], axis=1).dropna().to_numpy()
    L = years * TD
    IX = np.stack([stationary_idx(len(R), L, mean_block, rng) for _ in range(n_paths)])
    GC, GS = 1 + R[IX, 0], 1 + R[IX, 1]
    out = []
    base = None
    for f in fractions:
        c, s = np.full(n_paths, 1.0 - f), np.full(n_paths, float(f))
        basis = c.copy()
        peak, mdd = np.ones(n_paths), np.zeros(n_paths)
        for t in range(L):
            c = c * GC[:, t]
            s = s * GS[:, t]
            tot = c + s
            if f > 0 and policy != "never":
                yearly = np.full(n_paths, (t + 1) % TD == 0)
                out_band = np.abs(s / tot - f) > band
                trig = {"annual": yearly, "band": out_band, "annual_tol": yearly & out_band}.get(policy, yearly | out_band)
                if trig.any():
                    x = np.where(trig, s - f * tot, 0.0)            # > 0: sells the sleeve and buys core
                    sell = np.clip(-x, 0.0, None)                   # core sale
                    frac = np.divide(sell, c, out=np.zeros(n_paths), where=c > 0)
                    taxp = tax * np.clip(sell - basis * frac, 0.0, None)
                    basis = basis * (1 - frac) + np.clip(x, 0.0, None)
                    c = c + x
                    s = s - x - taxp
                    tot = c + s
            peak = np.maximum(peak, tot)
            mdd = np.minimum(mdd, tot / peak - 1)
        liq = c + s - tax * np.clip(c - basis, 0.0, None)
        if f == 0:
            base = liq
        out.append(pd.DataFrame({"path": np.arange(n_paths), "f": f, "cagr": liq ** (1 / years) - 1, "max_dd": mdd,
                                 "beats_core": (liq > base) if f > 0 else np.nan, "sleeve_final": s / (c + s)}))
    return pd.concat(out, ignore_index=True)


def summarize_joint(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("f")
    return pd.DataFrame({"CAGR p5": g.cagr.quantile(.05), "CAGR median": g.cagr.median(), "CAGR p95": g.cagr.quantile(.95),
                         "Max DD median": g.max_dd.median(), "Max DD p5 (worst)": g.max_dd.quantile(.05),
                         "P(DD worse than −30%)": g.max_dd.apply(lambda s: (s < -0.30).mean()),
                         "P(beat the core without the sleeve)": g.beats_core.apply(lambda s: s.astype(float).mean()),
                         "final sleeve median": g.sleeve_final.median()})
