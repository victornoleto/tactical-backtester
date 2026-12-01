"""Extended simulator for the audit (copy of tbt.sim._run with options; the original is untouched).

With all options at their defaults, the result is IDENTICAL to that of tbt.sim.simulate (see
audit/sim/check_sim2_regression.py). Options:

  carry_loss   : carries over losses from previous years (Law 14,754/2023)
  cash_ret     : daily return on cash (Series by date), applied to the cash balance
  cost_bps     : scalar or dict {ticker: bps}
  ffill_px     : NaN close is valued at the last valid price (the original values the position at ZERO)
  fx           : BRL/USD Series (PTAX): average cost and gain computed in reais; tax paid in USD
  div, div_tax : dividends per share (DataFrame dates × tickers, on the ex date) credited to cash,
                 net of the div_tax rate (scalar or dict). Use with UNadjusted prices.
  lots         : DataFrame (dates × tickers) with the lot size in shares; None = fractional shares.
                 In whole-share mode the target is rounded down and the remainder stays in cash.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from tbt.sim import SimResult, SimRun


def _run2(W, O, C, dates, tickers, *, exec_mode, cost, rebalance, threshold, tax_rate, initial, min_change,
          carry_loss=False, cash_ret=None, ffill_px=False, fx=None, div=None, div_tax=None, lots=None) -> SimRun:
    n, k = W.shape
    cost_k = np.broadcast_to(np.asarray(cost, float), (k,)).copy()
    uniform_cost = bool(np.all(cost_k == cost_k[0])) if k else True
    dtax = np.zeros(k) if div_tax is None else np.broadcast_to(np.asarray(div_tax, float), (k,)).copy()
    sh = np.zeros(k)
    avg = np.zeros(k)          # average cost in the accounting currency (USD, or BRL if fx)
    cash = initial
    realized: dict[int, float] = {}
    tax_rows = []
    ledger = []
    EQ = np.empty(n)
    H = np.empty((n, k))
    trade_days = 0
    loss_bank = 0.0
    div_gross = 0.0
    div_wh = 0.0
    change = np.zeros(n, bool)
    last = None
    for i in range(n):
        if last is None or np.abs(W[i] - last).max() > min_change:
            change[i] = True
            last = W[i]
    Cv = C.copy()
    if ffill_px:
        Cv = pd.DataFrame(C).ffill().to_numpy()
    cur = 0  # index of the current day (for fx)

    def rate():
        return 1.0 if fx is None else fx[cur]

    def sell(j, qty, px, d):
        nonlocal cash
        fee = qty * px * cost_k[j]
        if fx is None:   # same expression as the original (bit-for-bit equality)
            pnl = qty * (px - avg[j]) - fee
        else:
            pnl = (qty * px - fee) * rate() - qty * avg[j]
        cash += qty * px - fee
        sh[j] -= qty
        if sh[j] < 1e-12:
            sh[j] = 0.0
            avg[j] = 0.0
        realized[d.year] = realized.get(d.year, 0.0) + pnl
        ledger.append((d, tickers[j], "SELL", qty, px, qty * px, fee, pnl))

    def buy(j, qty, px, d):
        nonlocal cash
        fee = qty * px * cost_k[j]
        if fx is None:
            avg[j] = (avg[j] * sh[j] + qty * px + fee) / (sh[j] + qty)
        else:
            avg[j] = (avg[j] * sh[j] + (qty * px + fee) * rate()) / (sh[j] + qty)
        sh[j] += qty
        cash -= qty * px + fee
        ledger.append((d, tickers[j], "BUY", qty, px, qty * px, fee, np.nan))

    def rebalance_to(tgt, px, d):
        px_ok = np.isfinite(px) & (px > 0)
        tgt = np.where(px_ok, tgt, 0.0)
        val = sh * np.where(px_ok, px, 0.0)
        eq = cash + val.sum()
        tv = tgt * eq
        est_fee = np.abs(tv - val).sum() * cost_k[0] if uniform_cost else (np.abs(tv - val) * cost_k).sum()
        tv = tgt * (eq - est_fee)
        traded = False
        if lots is None:
            delta = tv - val
            for j in np.where(delta < -1e-8)[0]:
                if px_ok[j]:
                    sell(j, min(sh[j], -delta[j] / px[j]), px[j], d)
                    traded = True
            for j in np.where(delta > 1e-8)[0]:
                buy(j, delta[j] / px[j], px[j], d)
                traded = True
            return traded
        lot = lots[cur]
        safe_px = np.where(px_ok, px, 1.0)
        tgt_sh = np.where(px_ok, np.floor(tv / safe_px / lot + 1e-9) * lot, sh)
        dsh = tgt_sh - sh
        for j in np.where(dsh < -1e-9)[0]:
            sell(j, min(sh[j], -dsh[j]), px[j], d)
            traded = True
        for j in np.where(dsh > 1e-9)[0]:
            q = dsh[j]
            unit = px[j] * (1 + cost_k[j])
            if q * unit > cash + 1e-9:   # do not buy beyond cash (whole shares)
                q = np.floor(max(cash, 0.0) / unit / lot[j] + 1e-9) * lot[j]
            if q > 0:
                buy(j, q, px[j], d)
                traded = True
        return traded

    def pay_tax(year, px, d):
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
        tax_ccy = tax_rate * max(0.0, taxable)
        tax = tax_ccy / rate()
        tax_rows.append({"year": year, "realized": gain, "tax": tax})
        if tax <= 0:
            return
        if cash < tax:
            val = sh * px
            need = (tax - cash) / (1 - (cost_k.max() if k else 0.0))
            tot = val.sum()
            if tot > 0:
                for j in np.where(val > 0)[0]:
                    q = need * val[j] / tot / px[j]
                    if lots is not None:
                        q = np.ceil(q / lots[cur][j] - 1e-9) * lots[cur][j]
                    sell(j, min(sh[j], q), px[j], d)
        cash -= tax

    pending = None
    for i in range(n):
        cur = i
        d = dates[i]
        if cash_ret is not None:
            cash *= 1.0 + cash_ret[i]
        if div is not None:
            dv = sh * div[i]
            if dv.any():
                div_gross += float(dv.sum())
                div_wh += float((dv * dtax).sum())
                cash += float((dv * (1 - dtax)).sum())
        exec_px = O[i] if exec_mode == "next_open" else C[i]
        exec_px = np.where(np.isfinite(exec_px) & (exec_px > 0), exec_px, C[i])
        if i > 0 and d.year != dates[i - 1].year and tax_rate > 0:
            pay_tax(dates[i - 1].year, np.nan_to_num(exec_px), d)
        if exec_mode == "next_open":
            tgt, do = pending if pending is not None else (None, False)
        else:
            tgt, do = W[i], change[i]
        if tgt is not None:
            if not do and rebalance == "threshold":
                val = sh * np.nan_to_num(exec_px)
                eq = cash + val.sum()
                do = eq > 0 and np.abs(val / eq - tgt).max() > threshold
            if do and rebalance_to(tgt, exec_px, d):
                trade_days += 1
        if exec_mode == "next_open":
            pending = (W[i], change[i])
        cl = np.nan_to_num(Cv[i])
        EQ[i] = cash + (sh * cl).sum()
        H[i] = sh * cl / EQ[i] if EQ[i] > 0 else 0.0

    cur = n - 1
    last_year = dates[-1].year
    cl = np.nan_to_num(Cv[-1])
    if fx is None and uniform_cost and k:
        unreal = float((sh * (cl * (1 - cost_k[0]) - avg)).sum())
    else:
        unreal = float((sh * cl * (1 - cost_k)).sum() * rate() - (sh * avg).sum())
    final_gain = realized.get(last_year, 0.0) + unreal - (loss_bank if carry_loss else 0.0)
    sell_fee = float((sh * cl).sum() * cost_k[0]) if (uniform_cost and k) else float((sh * cl * cost_k).sum())
    liq = EQ[-1] - sell_fee - tax_rate * max(0.0, final_gain) / rate()

    w = pd.DataFrame(H, dates, tickers)
    w["CASH"] = 1.0 - w.sum(axis=1)
    led = pd.DataFrame(ledger, columns=["date", "ticker", "side", "qty", "price", "value", "fee", "pnl"])
    yrs = sorted({d.year for d in dates})
    tx = pd.DataFrame(tax_rows) if tax_rows else pd.DataFrame(columns=["year", "realized", "tax"])
    for y in yrs:
        if y not in set(tx["year"]):
            g = realized.get(y, 0.0)
            tx = pd.concat([tx, pd.DataFrame([{"year": y, "realized": g, "tax": tax_rate * max(0.0, g) / rate(),
                                               "pending": True}])], ignore_index=True)
    run = SimRun(pd.Series(EQ, dates), w, led, tx.sort_values("year").reset_index(drop=True), liq, trade_days)
    run.div_gross, run.div_withheld = div_gross, div_wh   # type: ignore[attr-defined]
    return run


def simulate2(weights: pd.DataFrame, opens: pd.DataFrame, closes: pd.DataFrame, *, start=None, end=None,
              exec: str = "next_open", cost_bps=5.0, rebalance: str = "on_change", threshold: float = 0.01,
              tax_rate: float = 0.15, initial: float = 10_000.0, min_change: float = 0.05, with_net: bool = True,
              name: str = "strategy", carry_loss: bool = False, cash_ret: pd.Series | None = None,
              ffill_px: bool = False, fx: pd.Series | None = None, div: pd.DataFrame | None = None,
              div_tax=None, lots: pd.DataFrame | None = None, trade_map: dict | None = None) -> SimResult:
    """trade_map: {signal ticker: traded ticker} (e.g. {"QQQ": "QQQM"}); the weights are transferred."""
    weights = weights.copy()
    if trade_map:
        for a, b in trade_map.items():
            if a in weights:
                weights[b] = weights.get(b, 0.0) + weights[a]
                weights = weights.drop(columns=a)
    tickers = [c for c in weights.columns if c != "CASH" and (weights[c] != 0).any()]
    W = weights.reindex(closes.index).ffill().fillna(0.0)[tickers]
    C, O = closes[tickers], opens[tickers]
    idx = C.loc[start:end].index
    W, C, O = W.loc[idx], C.loc[idx], O.loc[idx]

    def per_ticker(v, default=0.0):
        if v is None:
            return None
        if isinstance(v, dict):
            return np.array([v.get(t, v.get("*", default)) for t in tickers], float)
        return float(v)

    cost = per_ticker(cost_bps)
    cost = cost / 1e4
    kw = dict(exec_mode=exec, cost=cost, rebalance=rebalance, threshold=threshold, initial=initial,
              min_change=min_change, carry_loss=carry_loss, ffill_px=ffill_px,
              cash_ret=None if cash_ret is None else cash_ret.reindex(idx).fillna(0.0).to_numpy(float),
              fx=None if fx is None else fx.reindex(idx).ffill().bfill().to_numpy(float),
              div=None if div is None else div.reindex(index=idx, columns=tickers).fillna(0.0).to_numpy(float),
              div_tax=per_ticker(div_tax),
              lots=None if lots is None else lots.reindex(index=idx, columns=tickers).ffill().bfill().fillna(1.0)
              .to_numpy(float))
    args = (W.to_numpy(float), O.to_numpy(float), C.to_numpy(float), idx, tickers)
    gross = _run2(*args, tax_rate=0.0, **kw)
    net = _run2(*args, tax_rate=tax_rate, **kw) if with_net else gross
    return SimResult(name=name, gross=gross, net=net, params={"exec": exec})


def summary(s: SimResult, rf: pd.Series | None = None) -> dict:
    """Main metrics (gross and after tax). rf: daily return of the risk-free asset (e.g. BIL)."""
    out = {}
    for which, run in (("gross", s.gross), ("net", s.net)):
        eq = run.equity
        r = eq.pct_change().iloc[1:]
        yrs = (eq.index[-1] - eq.index[0]).days / 365.25
        out[f"cagr_{which}"] = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1
        out[f"cagr_liq_{which}"] = (run.liquidation_after_tax / eq.iloc[0]) ** (1 / yrs) - 1
        out[f"sharpe_{which}"] = r.mean() / r.std() * np.sqrt(252)
        if rf is not None:
            x = r - rf.reindex(r.index).fillna(0.0)
            out[f"sharpe_rf_{which}"] = x.mean() / x.std() * np.sqrt(252)
        out[f"maxdd_{which}"] = (eq / eq.cummax() - 1).min()
    out["rot_yr"] = s.gross.trade_days / yrs
    return out
