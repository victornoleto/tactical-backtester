"""Day's allocation of the leveraged (or normal) Blend 4, with Alpaca data.

    uv run python -m scripts.signal.blend4_today                    # last closed trading day
    uv run python -m scripts.signal.blend4_today --date 2025-04-07  # as if it were that day's close
    uv run python -m scripts.signal.blend4_today --normal           # Blend 4 without leverage
    uv run python -m scripts.signal.blend4_today --json             # machine-readable output

Run after the close (16:00 ET). Downloads from Alpaca the adjusted daily history of the signal assets
and returns, for the day: the asset of each rule and the condition that decided it, the target compared with the
previous session's and, via the 5 p.p. band, whether there are orders for the next open.

The rules are those in output/blend4/diagram/leveraged_blend4_rules.png: the four Composer trees
rewritten as lists in which the first true condition decides. Signals always use the original
assets; the leveraged version only swaps the asset bought (QQQ→QLD, QLD→TQQQ, SPY→SSO).

The band state (the last executed target) is rebuilt by replaying every day since the start
of the history, so the script keeps no state file. Limit: the Alpaca history starts in
2016 and the 200-day RSI (Wilder) only converges with the long-history one in Oct/2018; decisions
are valid from 2019 on (from 2019 to 2026 they match the study's backtest day by day).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from tbt import indicators as ind
from tbt.ohlc import fetch_alpaca, has_alpaca

SIGNAL = ["SPY", "QQQ", "BND", "IEF", "TLT", "PSQ", "SHY"]  # PSQ and SHY enter the filter of rule 4
LEV = {"QQQ": "QLD", "QLD": "TQQQ", "SPY": "SSO"}
BAND = 0.05           # only trades if some asset drifts further than this from the last executed target
VALID_FROM = "2019-01-01"  # RSI200 (Wilder) warm-up over the Alpaca history, which starts in 2016
NAMES = ["Simple S&P 500", "Pop Bot", "Beat The Market V2", "QLD For The Long Term"]

# Text of each rule row, in the diagrams' order (the index is the row that decided).
ROWS = [
    ["UP (SMA21 SPY > SMA210 SPY)", "RSI10(QQQ) < 30", "SPY > SMA31(SPY)", "else"],
    ["RSI20(BND) <= RSI20(SPY)", "RSI60(SPY) > 50", "RSI200(IEF) < RSI200(TLT)", "else"],
    ["UP and (RSI10 QQQ > 80 or RSI60 QQQ > 60 or Vol7 QQQ > 3%)", "UP", "RSI10(QQQ) < 30 and RSI2(QQQ) < 30",
     "RSI10(QQQ) < 30", "SPY > SMA31(SPY)", "else"],
    ["SPY > SMA200(SPY) and RSI10(QQQ) > 81", "SPY > SMA200(SPY)", "RSI10(QQQ) < 30", "RSI10(SPY) < 30",
     "QQQ < SMA20(QQQ): the one with the higher RSI10 between PSQ and SHY", "else"],
]


# ---------------------------------------------------------------- data
def download(start: str = "2016-01-01", tickers: list[str] = SIGNAL) -> pd.DataFrame:
    """Adjusted closes (dividends and splits) from Alpaca, only with sessions already closed."""
    if not has_alpaca():
        sys.exit("Missing ALPACA_API_KEY_ID / ALPACA_API_SECRET_KEY in .env")
    bars = fetch_alpaca(tickers, start=start)
    C = pd.DataFrame({t: bars[t]["close"] for t in tickers}).sort_index().dropna()
    # During the session Alpaca already returns today's bar, still partial: drop it.
    now = datetime.now(ZoneInfo("America/New_York"))
    if len(C) and C.index[-1].date() == now.date() and (now.hour, now.minute) < (16, 15):
        C = C.iloc[:-1]
    return C


# ---------------------------------------------------------------- rules
def indicators(C: pd.DataFrame) -> pd.DataFrame:
    spy, qqq = C["SPY"], C["QQQ"]
    sma, rsi = ind.sma, ind.rsi
    return pd.DataFrame({
        "SPY": spy, "QQQ": qqq,
        "SMA21_SPY": sma(spy, 21), "SMA210_SPY": sma(spy, 210), "SMA31_SPY": sma(spy, 31), "SMA200_SPY": sma(spy, 200),
        "SMA20_QQQ": sma(qqq, 20),
        "RSI10_QQQ": rsi(qqq, 10), "RSI60_QQQ": rsi(qqq, 60), "RSI2_QQQ": rsi(qqq, 2),
        "RSI10_SPY": rsi(spy, 10), "RSI20_SPY": rsi(spy, 20), "RSI60_SPY": rsi(spy, 60),
        "RSI20_BND": rsi(C["BND"], 20), "RSI200_IEF": rsi(C["IEF"], 200), "RSI200_TLT": rsi(C["TLT"], 200),
        "RSI10_PSQ": rsi(C["PSQ"], 10), "RSI10_SHY": rsi(C["SHY"], 10),
        "VOL7_QQQ": qqq.pct_change().rolling(7).std() * 100,
    })


def _first(conds: list[tuple[pd.Series, object]], idx) -> tuple[pd.Series, pd.Series]:
    """First true condition: (asset, row number starting from 1)."""
    asset = pd.Series(None, index=idx, dtype=object)
    row = pd.Series(0, index=idx)
    for k, (cond, a) in enumerate(conds, 1):
        a = a if isinstance(a, pd.Series) else pd.Series(a, index=idx)
        hit = cond.fillna(False).astype(bool) & asset.isna()
        asset = asset.where(~hit, a)
        row = row.where(~hit, k)
    return asset, row


def rules(C: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """For each day: asset of each rule (original signal), row that decided and the indicators."""
    I = indicators(C)
    idx, T = I.index, pd.Series(True, index=I.index)
    uptrend = I.SMA21_SPY > I.SMA210_SPY
    up = I.SPY > I.SMA200_SPY
    test_ = I.RSI20_BND > I.RSI20_SPY
    psq_shy = pd.Series(np.where(I.RSI10_PSQ >= I.RSI10_SHY, "PSQ", "SHY"), index=idx)
    out = [
        _first([(uptrend, "QQQ"), (I.RSI10_QQQ < 30, "QQQ"), (I.SPY > I.SMA31_SPY, "QQQ"), (T, "SHY")], idx),
        _first([(~test_, "BIL"), (I.RSI60_SPY > 50, "QLD"), (I.RSI200_IEF < I.RSI200_TLT, "QLD"), (T, "BIL")], idx),
        _first([(uptrend & ((I.RSI10_QQQ > 80) | (I.RSI60_QQQ > 60) | (I.VOL7_QQQ > 3)), "SHY"), (uptrend, "QQQ"),
                ((I.RSI10_QQQ < 30) & (I.RSI2_QQQ < 30), "QQQ"), (I.RSI10_QQQ < 30, "SHY"),
                (I.SPY > I.SMA31_SPY, "QQQ"), (T, "SHY")], idx),
        _first([(up & (I.RSI10_QQQ > 81), "PSQ"), (up, "QQQ"), (I.RSI10_QQQ < 30, "QLD"),
                (I.RSI10_SPY < 30, "SPY"), (I.QQQ < I.SMA20_QQQ, psq_shy), (T, "QQQ")], idx),
    ]
    A = pd.DataFrame({f"r{i + 1}": a for i, (a, _) in enumerate(out)})
    R = pd.DataFrame({f"r{i + 1}": r for i, (_, r) in enumerate(out)})
    # Only days on which every indicator exists count (comparisons with NaN give false, not "else").
    ok = I.notna().all(axis=1)
    return A[ok], R[ok], I[ok]


def target(A: pd.DataFrame, lev: bool = True) -> pd.DataFrame:
    """25% in each rule's asset, summed by asset (with the leveraged version's swap)."""
    m = LEV if lev else {}
    W: dict[str, pd.Series] = {}
    for c in A.columns:
        for t in A[c].dropna().unique():
            k = m.get(t, t)
            W[k] = W.get(k, 0) + (A[c] == t) * 0.25
    order = ["QQQ", "QLD", "TQQQ", "SPY", "SSO", "PSQ", "SHY", "BIL"]
    W = pd.DataFrame(W).fillna(0.0)
    return W[[t for t in order if t in W]]


def executed(W: pd.DataFrame, band: float = BAND) -> tuple[pd.DataFrame, pd.Series]:
    """Last executed target on each day and whether the day generated an order (same rule as tbt/sim.py)."""
    X = W.to_numpy(float)
    E = np.empty_like(X)
    trade = np.zeros(len(X), bool)
    last = None
    for i in range(len(X)):
        if last is None or np.abs(X[i] - last).max() > band:
            last, trade[i] = X[i], True
        E[i] = last
    return pd.DataFrame(E, index=W.index, columns=W.columns), pd.Series(trade, index=W.index)


def decide(C: pd.DataFrame, lev: bool = True) -> dict:
    """Everything the report needs, for every day (vectorized)."""
    A, R, I = rules(C)
    A, R, I = A.loc[VALID_FROM:], R.loc[VALID_FROM:], I.loc[VALID_FROM:]
    W = target(A, lev)
    E, trade = executed(W)
    return dict(A=A, R=R, I=I, W=W, E=E, trade=trade, lev=lev)


# ---------------------------------------------------------------- report
def _pct(w: pd.Series) -> str:
    w = w[w > 1e-9]
    return " + ".join(f"{v:.0%} {t}" for t, v in w.items()) or "100% cash"


def day(D: dict, d: pd.Timestamp) -> dict:
    """Summary of one day (d must be in the index)."""
    i = D["W"].index.get_loc(d)
    m = LEV if D["lev"] else {}
    prev = D["W"].index[i - 1] if i > 0 else None
    w, e_prev = D["W"].loc[d], (D["E"].iloc[i - 1] if i > 0 else D["W"].loc[d] * 0)
    rules_ = []
    for k in range(4):
        c = f"r{k + 1}"
        a, row = D["A"].at[d, c], int(D["R"].at[d, c])
        a0 = D["A"].at[prev, c] if prev is not None else None
        rules_.append(dict(rule=NAMES[k], asset=m.get(a, a), row=row, condition=ROWS[k][row - 1],
                            yesterday=(m.get(a0, a0) if a0 else None), changed=(a0 is not None and a0 != a)))
    delta = (w - e_prev)
    orders = {t: float(v) for t, v in delta.items() if abs(v) > 1e-9} if bool(D["trade"].loc[d]) else {}
    return dict(
        date=str(d.date()), version="leveraged" if D["lev"] else "normal",
        rules=rules_,
        target={t: float(v) for t, v in w.items() if v > 1e-9},
        target_yesterday={t: float(v) for t, v in D["W"].iloc[i - 1].items() if v > 1e-9} if i > 0 else None,
        current_portfolio={t: float(v) for t, v in e_prev.items() if v > 1e-9},
        max_deviation=float(delta.abs().max()),
        trades=bool(D["trade"].loc[d]),
        orders=orders,
        indicators={k: round(float(v), 4) for k, v in D["I"].loc[d].items()},
    )


def text(r: dict) -> str:
    L = [f"{r['version'].capitalize()} Blend 4 — close of {r['date']}", ""]
    L.append("Rules (25% each):")
    for g in r["rules"]:
        mud = f"  ← CHANGED (was {g['yesterday']})" if g["changed"] else ""
        L.append(f"  {g['rule']:<22} {g['asset']:<5} row {g['row']}: {g['condition']}{mud}")
    fmt = lambda x: _pct(pd.Series(x)) if x else "—"  # noqa: E731
    L += ["", f"Today's target:    {fmt(r['target'])}", f"Yesterday's target: {fmt(r['target_yesterday'])}",
          f"Current portfolio: {fmt(r['current_portfolio'])}  (last executed target)",
          f"Max deviation:     {r['max_deviation'] * 100:.0f} p.p. (band: {BAND * 100:.0f} p.p.)", ""]
    if r["trades"]:
        L.append("ORDERS FOR THE NEXT OPEN (as % of equity):")
        for t, v in sorted(r["orders"].items(), key=lambda kv: kv[1]):  # sells first
            L.append(f"  {'SELL' if v < 0 else 'BUY':<8} {abs(v):>4.0%}  {t}")
    else:
        L.append("NO ORDER: no asset moved more than the band. Keep the portfolio.")
    I = r["indicators"]
    L += ["", "Indicators: "
          f"SPY {I['SPY']:.2f} (SMA21 {I['SMA21_SPY']:.2f}, SMA210 {I['SMA210_SPY']:.2f}, SMA200 {I['SMA200_SPY']:.2f}) · "
          f"RSI10 QQQ {I['RSI10_QQQ']:.1f} · RSI60 QQQ {I['RSI60_QQQ']:.1f} · Vol7 QQQ {I['VOL7_QQQ']:.2f}%"]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--date", help="evaluate at this day's close (YYYY-MM-DD); default: last trading day")
    ap.add_argument("--normal", action="store_true", help="Blend 4 without leverage")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    C = download()
    if a.date:
        C = C.loc[:a.date]  # nothing after the requested day enters the calculation
    D = decide(C, lev=not a.normal)
    if D["W"].empty:
        sys.exit(f"No valid days up to {a.date} (decisions are valid from {VALID_FROM}).")
    d = D["W"].index[-1]
    if a.date and d.date() != pd.Timestamp(a.date).date():
        print(f"(no trading session on {a.date}: using the last previous session, {d.date()})", file=sys.stderr)
    r = day(D, d)
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else text(r))


if __name__ == "__main__":
    main()
