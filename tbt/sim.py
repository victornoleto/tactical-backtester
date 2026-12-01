"""Share-based simulator: realistic execution (signal at the close, order at the next open) + Brazilian tax.

Execution:
- The target weights W[t] are decided at the close of t (with data up to t).
- exec="next_open": the order is executed at the OPEN of t+1 (manual trading).
- exec="close": executes at the close of t itself (Composer model, for validation; with the signal
  computed at 15:45 it is the model of an MOC order).
- rebalance="on_change": only trades when the target changes by more than `min_change` (default 5 p.p. in any
  asset, so the portfolio does not turn over on small changes of continuous weights); "threshold": also
  when any weight deviates from the target by more than `threshold`. `schedule` (dates) forces the rebalance on those
  days (periodic-rebalance symphonies).
- Cost = cost_bps on the traded value (scalar or dict per ticker) + optional `commission` per
  order (per share, with a minimum and a cap: see IBKR_FIXED and IBKR_TIERED).
- Fractional shares by default. `lots` (dates × tickers, in shares) turns on whole-share mode:
  the target is rounded down and the remainder stays in cash (MOC orders do not accept fractions).

Tax (rule requested by the user, based on Law 14,754/2023):
- Average cost per ticker (fees go into the cost and reduce the sale value).
- Realized profit/loss summed from 01/01 to 31/12; tax = tax_rate × max(0, sum).
- Losses are NOT carried over to following years (default). `carry_loss=True` carries them (text of the law).
- `fx` (BRL per USD, PTAX): average cost and gain computed in reais, as the law requires; the tax is
  converted back to USD on the payment date. Default: computed in USD.
- `div` + `div_tax`: cash dividends (use with prices NOT adjusted for dividends), net of
  withholding tax. Default: adjusted prices, where the dividend becomes a capital gain.
- The tax is paid on the first trading day of the following year, at the same execution moment as the orders;
  if cash is short, it sells pro rata (the result of those sales counts in the new year).
- `liquidation_after_tax`: net value if everything were sold at the last close (includes the tax of the
  current year and the tax on the not-yet-realized gain). It is the comparison basis with buy & hold, which
  defers the tax: use `cagr_liq` on both sides. The `net` curve only deducts the tax already paid.

Invalid inputs: negative weights and a weight sum above 1 raise ValueError (short selling and
margin leverage are not modeled; to lever up, use leveraged ETFs).
Missing close in the middle of the series: the position is valued at the last valid price.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from tbt.engine import Result
from tbt.metrics import stats as _stats

# IBKR Pro commission for US stocks and ETFs (USD). The cap is 1% of the order value.
IBKR_FIXED = {"per_share": 0.005, "min": 1.00, "max_pct": 0.01}
IBKR_TIERED = {"per_share": 0.0035, "min": 0.35, "max_pct": 0.01}


@dataclass
class SimRun:
    equity: pd.Series
    weights: pd.DataFrame
    ledger: pd.DataFrame
    taxes: pd.DataFrame          # per year: realized, tax
    liquidation_after_tax: float
    trade_days: int
    div_gross: float = 0.0       # dividends received (before withholding)
    div_withheld: float = 0.0    # tax withheld on dividends
    commissions: float = 0.0     # per-order commissions paid (besides the bps cost)


@dataclass
class SimResult:
    name: str
    gross: SimRun                # pre-tax
    net: SimRun                  # after tax
    params: dict = field(default_factory=dict)

    def as_result(self, which: str = "gross") -> Result:
        run = self.gross if which == "gross" else self.net
        eq = run.equity
        w = run.weights
        expo = 1.0 - w.get("CASH", 0.0)
        to = pd.Series(0.0, index=eq.index)
        if len(run.ledger):
            v = run.ledger.groupby("date")["value"].sum()
            to = (v.reindex(eq.index).fillna(0.0) / eq).fillna(0.0)
        trades = pd.DataFrame(columns=["entry", "exit", "days", "bars", "return", "avg_exposure", "open"])
        sfx = "" if which == "gross" else " [tax]"
        return Result(name=self.name + sfx, equity=eq, returns=eq.pct_change().fillna(0.0), weights=w,
                      turnover=to, exposure=expo, trades=trades, params=self.params)

    def stats(self, which: str = "gross", rf: pd.Series | None = None) -> dict:
        """rf: daily return of the risk-free asset (e.g. tbt.ohlc.risk_free); adds `sharpe_rf`."""
        run = self.gross if which == "gross" else self.net
        s = _stats(self.as_result(which))
        yrs = (run.equity.index[-1] - run.equity.index[0]).days / 365.25
        for k in ("n_trades", "trades_yr", "win_rate", "avg_trade", "avg_bars"):
            s.pop(k, None)
        s["rotations_yr"] = run.trade_days / yrs
        s["orders_yr"] = len(run.ledger) / yrs
        s["liq_after_tax"] = run.liquidation_after_tax
        liq_cagr = (run.liquidation_after_tax / run.equity.iloc[0]) ** (1 / yrs) - 1
        s["cagr_liq"] = liq_cagr
        s["tax_paid"] = float(run.taxes["tax"].sum()) if which == "net" and len(run.taxes) else 0.0
        if rf is not None:
            x = (run.equity.pct_change().iloc[1:] - rf.reindex(run.equity.index[1:]).fillna(0.0))
            sd = x.std()
            s["sharpe_rf"] = float(x.mean() / sd * np.sqrt(252)) if sd > 0 else np.nan
        return s


def _run(W: np.ndarray, O: np.ndarray, C: np.ndarray, dates: pd.DatetimeIndex, tickers: list[str], *,
         exec_mode: str, cost, rebalance: str, threshold: float, tax_rate: float,
         initial: float, min_change: float, carry_loss: bool = False, cash_ret=None, fx=None, div=None,
         div_tax=None, lots=None, commission: dict | None = None, schedule=None) -> SimRun:
    n, k = W.shape
    cost_k = np.broadcast_to(np.asarray(cost, float), (k,)).copy()
    uniform = bool(k == 0 or np.all(cost_k == cost_k[0]))
    c0 = float(cost_k[0]) if k else 0.0
    dtax = np.zeros(k) if div_tax is None else np.broadcast_to(np.asarray(div_tax, float), (k,)).copy()
    years = dates.year.to_numpy()
    # Valuation at the last valid close (a missing close does not zero the position).
    Cv0 = np.nan_to_num(pd.DataFrame(C).ffill().to_numpy()) if np.isnan(C).any() else C
    EX = np.where(np.isfinite(O) & (O > 0), O, C) if exec_mode == "next_open" else C
    EX0 = np.nan_to_num(EX)
    sh = np.zeros(k)
    avg = np.zeros(k)            # average cost in the accounting currency (USD, or BRL if fx)
    cash = initial
    realized: dict[int, float] = {}
    tax_rows = []
    ledger = []                  # (day, ticker, side, qty, price, value, fee, result)
    EQ = np.empty(n)
    H = np.empty((n, k))
    trade_days = 0
    loss_bank = 0.0
    div_gross = div_wh = comm_paid = 0.0
    cur = 0                      # index of the current day

    def rate():
        return 1.0 if fx is None else fx[cur]

    def comm(qty, px, j):
        if commission is None or qty <= 0:
            return 0.0
        real = qty / (lots[cur][j] if lots is not None else 1.0)
        c = max(commission.get("per_share", 0.0) * real, commission.get("min", 0.0))
        return min(c, commission.get("max_pct", 1.0) * qty * px)

    def sell(j, qty, px):
        nonlocal cash, comm_paid
        fee = qty * px * cost_k[j]
        if commission is not None:
            cm = comm(qty, px, j)
            fee += cm
            comm_paid += cm
        if fx is None:
            pnl = qty * (px - avg[j]) - fee
        else:
            pnl = (qty * px - fee) * rate() - qty * avg[j]
        cash += qty * px - fee
        sh[j] -= qty
        if sh[j] < 1e-12:
            sh[j] = 0.0
            avg[j] = 0.0
        y = int(years[cur])
        realized[y] = realized.get(y, 0.0) + pnl
        ledger.append((cur, j, "SELL", qty, px, qty * px, fee, pnl))

    def buy(j, qty, px):
        nonlocal cash, comm_paid
        fee = qty * px * cost_k[j]
        if commission is not None:
            cm = comm(qty, px, j)
            fee += cm
            comm_paid += cm
        if fx is None:
            avg[j] = (avg[j] * sh[j] + qty * px + fee) / (sh[j] + qty)
        else:
            avg[j] = (avg[j] * sh[j] + (qty * px + fee) * rate()) / (sh[j] + qty)
        sh[j] += qty
        cash -= qty * px + fee
        ledger.append((cur, j, "BUY", qty, px, qty * px, fee, np.nan))

    def rebalance_to(tgt, px):
        px_ok = np.isfinite(px) & (px > 0)
        all_ok = bool(px_ok.all())
        val = sh * (px if all_ok else np.where(px_ok, px, Cv0[cur]))
        eq = cash + val.sum()
        tv = tgt * eq
        if not all_ok:           # no price to trade at: keeps the position as is
            tv = np.where(px_ok, tv, val)
        est_fee = np.abs(tv - val).sum() * c0 if uniform else (np.abs(tv - val) * cost_k).sum()
        if commission is not None:
            safe = np.where(px_ok, px, 1.0)
            est_fee += sum(comm(abs(tv[j] - val[j]) / safe[j], safe[j], j)
                           for j in np.where(np.abs(tv - val) > 1e-8)[0])
        tv = tgt * (eq - est_fee)
        if not all_ok:
            tv = np.where(px_ok, tv, val)
        traded = False
        if lots is None:
            delta = tv - val
            for j in np.where(delta < -1e-8)[0]:
                if px_ok[j]:
                    sell(j, min(sh[j], -delta[j] / px[j]), px[j])
                    traded = True
            for j in np.where(delta > 1e-8)[0]:
                q = delta[j] / px[j]
                if commission is not None:      # with a fixed commission, do not buy beyond cash
                    unit = px[j] * (1 + cost_k[j])
                    cm = comm(q, px[j], j)
                    if q * unit + cm > cash:
                        q = max(cash - cm, 0.0) / unit
                    if q * px[j] < 1e-8:
                        continue
                buy(j, q, px[j])
                traded = True
            return traded
        lot = lots[cur]
        safe = np.where(px_ok, px, 1.0)
        tgt_sh = np.where(px_ok, np.floor(tv / safe / lot + 1e-9) * lot, sh)
        dsh = tgt_sh - sh
        for j in np.where(dsh < -1e-9)[0]:
            sell(j, min(sh[j], -dsh[j]), px[j])
            traded = True
        for j in np.where(dsh > 1e-9)[0]:
            q = dsh[j]
            unit = px[j] * (1 + cost_k[j])
            cm = comm(q, px[j], j)
            if q * unit + cm > cash + 1e-9:     # do not buy beyond cash (whole shares)
                q = np.floor(max(cash - cm, 0.0) / unit / lot[j] + 1e-9) * lot[j]
            if q > 0:
                buy(j, q, px[j])
                traded = True
        return traded

    def pay_tax(year, px):
        nonlocal cash, loss_bank
        gain = realized.get(year, 0.0)
        taxable = gain
        if carry_loss:
            if gain < 0:
                loss_bank += -gain
                taxable = 0.0
            else:
                use = min(loss_bank, gain)
                loss_bank -= use
                taxable = gain - use
        tax = tax_rate * max(0.0, taxable) / rate()
        tax_rows.append({"year": year, "realized": gain, "tax": tax})
        if tax <= 0:
            return
        if cash < tax:
            val = sh * px
            need = (tax - cash) / (1 - (cost_k.max() if k else 0.0))
            if commission is not None:
                need += commission.get("min", 0.0) * int((val > 0).sum())
            tot = val.sum()
            if tot > 0:
                for j in np.where(val > 0)[0]:
                    q = need * val[j] / tot / px[j]
                    if lots is not None:
                        q = np.ceil(q / lots[cur][j] - 1e-9) * lots[cur][j]
                    sell(j, min(sh[j], q), px[j])
        cash -= tax

    # Only trades on a target change when it moves away by more than `min_change` (in any asset) from the
    # last target marked or executed (a rebalance triggered by the band also updates the reference).
    last = None

    def mark(i):
        nonlocal last
        if last is None or (k and np.abs(W[i] - last).max() > min_change):
            last = W[i]
            return True
        return False

    pending = None  # target decided at the previous close (next_open mode)
    for i in range(n):
        cur = i
        if cash_ret is not None:
            cash *= 1.0 + cash_ret[i]
        if div is not None:
            dv = sh * div[i]
            if dv.any():
                div_gross += float(dv.sum())
                div_wh += float((dv * dtax).sum())
                cash += float((dv * (1 - dtax)).sum())
        exec_px = EX[i]
        if i > 0 and years[i] != years[i - 1] and tax_rate > 0:
            pay_tax(int(years[i - 1]), EX0[i])
        if exec_mode == "next_open":
            tgt, do = pending if pending is not None else (None, False)
        else:
            tgt, do = W[i], mark(i) or bool(schedule is not None and schedule[i])
        if tgt is not None:
            band = False
            if not do and rebalance == "threshold" and k:
                val = sh * EX0[i]
                eq = cash + val.sum()
                band = do = bool(eq > 0 and np.abs(val / eq - tgt).max() > threshold)
            if do and rebalance_to(tgt, exec_px):
                trade_days += 1
                if band:
                    last = tgt
        if exec_mode == "next_open":
            pending = (W[i], mark(i) or bool(schedule is not None and schedule[i]))
        cl = Cv0[i]
        EQ[i] = cash + (sh * cl).sum()
        H[i] = sh * cl / EQ[i] if EQ[i] > 0 else 0.0

    # tax of the last year not yet paid + tax on unrealized gain at liquidation
    cur = n - 1
    last_year = int(years[-1])
    cl = Cv0[-1]
    if fx is None and uniform:
        unreal = float((sh * (cl * (1 - c0) - avg)).sum())
        sell_fee = float((sh * cl).sum() * c0)
    else:
        unreal = float((sh * cl * (1 - cost_k)).sum() * rate() - (sh * avg).sum())
        sell_fee = float((sh * cl * cost_k).sum())
    final_gain = realized.get(last_year, 0.0) + unreal - (loss_bank if carry_loss else 0.0)
    liq = EQ[-1] - sell_fee - tax_rate * max(0.0, final_gain) / rate()

    w = pd.DataFrame(H, dates, tickers)
    w["CASH"] = 1.0 - w.sum(axis=1)
    cols = ["date", "ticker", "side", "qty", "price", "value", "fee", "pnl"]
    if ledger:
        led = pd.DataFrame(ledger, columns=cols)
        led["date"] = dates[led["date"].to_numpy()]
        led["ticker"] = np.asarray(tickers, dtype=object)[led["ticker"].to_numpy()]
    else:
        led = pd.DataFrame({c: pd.Series(dtype="datetime64[ns]" if c == "date" else object if c in ("ticker", "side")
                                         else float) for c in cols})
    tx = pd.DataFrame(tax_rows) if tax_rows else pd.DataFrame(columns=["year", "realized", "tax"])
    # years with no recorded payment (e.g. the last year) appear with the realized result and the pending tax
    for y in sorted(set(years.tolist())):
        if y not in set(tx["year"]):
            g = realized.get(y, 0.0)
            tx = pd.concat([tx, pd.DataFrame([{"year": y, "realized": g, "tax": tax_rate * max(0.0, g) / rate(),
                                               "pending": True}])], ignore_index=True)
    return SimRun(pd.Series(EQ, dates), w, led, tx.sort_values("year").reset_index(drop=True), liq, trade_days,
                  div_gross, div_wh, comm_paid)


def simulate(weights: pd.DataFrame, opens: pd.DataFrame, closes: pd.DataFrame, *, start=None, end=None,
             exec: str = "next_open", cost_bps=5.0, rebalance: str = "on_change",
             threshold: float = 0.01, tax_rate: float = 0.15, initial: float = 10_000.0,
             min_change: float = 0.05, with_net: bool = True,
             name: str = "strategy", params: dict | None = None,
             carry_loss: bool = False, cash_ret: pd.Series | None = None, fx: pd.Series | None = None,
             div: pd.DataFrame | None = None, div_tax=None, lots: pd.DataFrame | None = None,
             trade_map: dict | None = None, commission: dict | None = None, schedule=None) -> SimResult:
    """Options beyond the default (all off by default; see the module docstring):
    cost_bps scalar or {ticker: bps, "*": default}; carry_loss; cash_ret (daily return on cash);
    fx (BRL/USD to compute the tax in reais); div/div_tax (cash dividends and withholding);
    lots (whole shares); trade_map {signal ticker: traded ticker}, e.g. {"QQQ": "QQQM"};
    commission (IBKR_FIXED or IBKR_TIERED); schedule (forced rebalance dates)."""
    weights = weights.copy()
    if trade_map:
        for a, b in trade_map.items():
            if a in weights:
                weights[b] = weights[b] + weights[a] if b in weights else weights[a]
                weights = weights.drop(columns=a)
    tickers = [c for c in weights.columns if c != "CASH" and (weights[c] != 0).any()]
    W = weights.reindex(closes.index).ffill().fillna(0.0)[tickers]
    C = closes[tickers]
    O = opens[tickers]
    idx = C.loc[start:end].index
    W, C, O = W.loc[idx], C.loc[idx], O.loc[idx]
    Wn = W.to_numpy(float)
    if Wn.size:
        if Wn.min() < -1e-9:
            raise ValueError("negative weights: the simulator does not model short selling (use inverse ETFs)")
        if Wn.sum(axis=1).max() > 1 + 1e-6:
            raise ValueError("sum of weights > 1: the simulator does not model margin leverage "
                             "(use leveraged ETFs or normalize the weights)")

    def per_ticker(v, default=0.0):
        if v is None:
            return None
        if isinstance(v, dict):
            return np.array([v.get(t, v.get("*", default)) for t in tickers], float)
        return float(v)

    cost = per_ticker(cost_bps, 5.0) / 1e4
    sched = None
    if schedule is not None:
        sched = idx.isin(pd.DatetimeIndex(schedule))
    kw = dict(exec_mode=exec, cost=cost, rebalance=rebalance, threshold=threshold, initial=initial,
              min_change=min_change, carry_loss=carry_loss, commission=commission, schedule=sched,
              cash_ret=None if cash_ret is None else cash_ret.reindex(idx).fillna(0.0).to_numpy(float),
              fx=None if fx is None else fx.reindex(idx).ffill().bfill().to_numpy(float),
              div=None if div is None else div.reindex(index=idx, columns=tickers).fillna(0.0).to_numpy(float),
              div_tax=per_ticker(div_tax),
              lots=None if lots is None else lots.reindex(index=idx, columns=tickers).ffill().bfill().fillna(1.0)
              .to_numpy(float))
    args = (Wn, O.to_numpy(float), C.to_numpy(float), idx, tickers)
    gross = _run(*args, tax_rate=0.0, **kw)
    net = _run(*args, tax_rate=tax_rate, **kw) if with_net else gross
    if with_net:
        # In the pre-tax version, `taxes` shows the theoretical tax per year on the pre-tax book. It is informational only:
        # that curve's equity paid no tax, so the value is above the tax actually paid.
        real = gross.ledger.dropna(subset=["pnl"]).groupby(gross.ledger["date"].dt.year)["pnl"].sum()
        gross.taxes = pd.DataFrame({"year": real.index, "realized": real.values,
                                    "tax": tax_rate * np.maximum(real.values, 0.0)})
    p = {"exec": exec, "cost_bps": cost_bps, "rebalance": rebalance, "tax_rate": tax_rate, **(params or {})}
    return SimResult(name=name, gross=gross, net=net, params=p)
