"""Day's M4UX allocation (the 30% sleeve of the final portfolio), with Alpaca data.

    uv run python -m scripts.signal.m4ux_today                     # last closed trading day
    uv run python -m scripts.signal.m4ux_today --date 2025-04-07   # as if it were that day's close
    uv run python -m scripts.signal.m4ux_today --share 0.34        # also check the sleeve band (M4UX / total)
    uv run python -m scripts.signal.m4ux_today --json

Run after the close (16:00 ET). Same four Blend 4 rules as scripts/signal/blend4_today.py, netted into
one TQQQ position (reports/02-blend4-optimization.md §14, scripts/blend4/m4ux.py):

    B = 2 × (weight in QQQ + SPY) + 3 × (weight in QLD) − (weight in PSQ)
    if B ≥ 0:  TQQQ = B / 3
    else:      PSQ = −B
    defense = the rest, in ZROZ if ZROZ > SMA200(ZROZ), else in BIL
    order at the next open only if some asset moved more than 5 p.p.

Weights are fractions of the sleeve. The sleeve band of the final portfolio (reports/06-final-portfolio.md) is
30% ± 5 p.p. of the total; the script cannot see your holdings, so pass --share to check it.
Decisions are valid from 2019 on (same warm-up limit as blend4_today).
"""
from __future__ import annotations

import argparse
import json
import sys

import pandas as pd

from scripts.signal import blend4_today as b4

TICKERS = b4.SIGNAL + ["ZROZ"]
SMA = 200
ASSETS = ["TQQQ", "PSQ", "ZROZ", "BIL"]
SLEEVE, SLEEVE_BAND = 0.30, 0.05


def zroz_up(zroz: pd.Series, n: int = SMA) -> pd.Series:
    """True while ZROZ closes above its n-day simple average (false during the warm-up)."""
    return zroz > zroz.rolling(n).mean()


def m4ux(W: pd.DataFrame, up: pd.Series) -> pd.DataFrame:
    """Blend 4 weights in the original assets (25% per rule) → M4UX weights."""
    g = lambda c: W[c] if c in W else pd.Series(0.0, index=W.index)  # noqa: E731
    B = 2 * (g("QQQ") + g("SPY")) + 3 * g("QLD") - g("PSQ")
    tqqq, psq = B.clip(lower=0) / 3, (-B).clip(lower=0)
    rest = 1 - tqqq - psq
    up = up.reindex(W.index).fillna(False).astype(bool)
    return pd.DataFrame({"TQQQ": tqqq, "PSQ": psq, "ZROZ": rest.where(up, 0.0), "BIL": rest.where(~up, 0.0)})


def decide(C: pd.DataFrame) -> dict:
    A, R, I = b4.rules(C)
    A, R, I = A.loc[b4.VALID_FROM:], R.loc[b4.VALID_FROM:], I.loc[b4.VALID_FROM:]
    W = b4.target(A, lev=False)
    g = lambda c: W[c] if c in W else pd.Series(0.0, index=W.index)  # noqa: E731
    B = 2 * (g("QQQ") + g("SPY")) + 3 * g("QLD") - g("PSQ")
    z, zs = C["ZROZ"].reindex(W.index), C["ZROZ"].rolling(SMA).mean().reindex(W.index)
    M = m4ux(W, zroz_up(C["ZROZ"]))
    E, trade = b4.executed(M)
    return dict(A=A, R=R, I=I, W=M, E=E, trade=trade, B=B, zroz=z, zroz_sma=zs)


def day(D: dict, d: pd.Timestamp, share: float | None = None) -> dict:
    i = D["W"].index.get_loc(d)
    prev = D["W"].index[i - 1] if i > 0 else None
    w = D["W"].loc[d]
    e_prev = D["E"].iloc[i - 1] if i > 0 else w * 0
    rules_ = []
    for k in range(4):
        c = f"r{k + 1}"
        a, row = D["A"].at[d, c], int(D["R"].at[d, c])
        a0 = D["A"].at[prev, c] if prev is not None else None
        rules_.append(dict(rule=b4.NAMES[k], asset=a, row=row, condition=b4.ROWS[k][row - 1],
                           yesterday=a0, changed=(a0 is not None and a0 != a)))
    delta = w - e_prev
    trades = bool(D["trade"].loc[d])
    r = dict(
        date=str(d.date()), rules=rules_, exposure_B=float(D["B"].loc[d]),
        zroz=float(D["zroz"].loc[d]), zroz_sma200=float(D["zroz_sma"].loc[d]),
        target={t: float(v) for t, v in w.items() if v > 1e-9},
        current_sleeve={t: float(v) for t, v in e_prev.items() if v > 1e-9},
        max_deviation=float(delta.abs().max()), trades=trades,
        orders={t: float(v) for t, v in delta.items() if abs(v) > 1e-9} if trades else {},
    )
    if share is not None:
        out = abs(share - SLEEVE) > SLEEVE_BAND
        r["sleeve"] = dict(share=share, target=SLEEVE, band=SLEEVE_BAND, transfer=out,
                           transfer_to_sleeve=(SLEEVE - share) if out else 0.0)
    return r


def text(r: dict) -> str:
    pct = lambda x: " + ".join(f"{v:.0%} {t}" for t, v in x.items()) or "—"  # noqa: E731
    L = [f"M4UX — close of {r['date']}", "", "Rules (25% each, original assets):"]
    for g in r["rules"]:
        mud = f"  ← CHANGED (was {g['yesterday']})" if g["changed"] else ""
        L.append(f"  {g['rule']:<22} {g['asset']:<5} row {g['row']}: {g['condition']}{mud}")
    side = "above" if r["zroz"] > r["zroz_sma200"] else "below"
    L += ["", f"Nasdaq exposure B: {r['exposure_B']:.2f}x  →  TQQQ = B/3",
          f"ZROZ {r['zroz']:.2f} is {side} its SMA200 ({r['zroz_sma200']:.2f})  →  defense in {'ZROZ' if side == 'above' else 'BIL'}",
          "", f"Today's target (of the sleeve):  {pct(r['target'])}",
          f"Current sleeve (last executed):  {pct(r['current_sleeve'])}",
          f"Max deviation: {r['max_deviation'] * 100:.0f} p.p. (band: {b4.BAND * 100:.0f} p.p.)", ""]
    if r["trades"]:
        L.append("ORDERS FOR THE NEXT OPEN (% of the sleeve · % of the portfolio at a 30% sleeve):")
        for t, v in sorted(r["orders"].items(), key=lambda kv: kv[1]):  # sells first
            L.append(f"  {'SELL' if v < 0 else 'BUY':<5} {abs(v):>4.0%} · {abs(v) * SLEEVE:>5.1%}  {t}")
    else:
        L.append("NO ORDER: no asset moved more than the band. Keep the sleeve.")
    s = r.get("sleeve")
    if s:
        L.append("")
        if s["transfer"]:
            way = "core → M4UX" if s["transfer_to_sleeve"] > 0 else "M4UX → core"
            L.append(f"SLEEVE OUT OF BAND: {s['share']:.1%} of the total (25%–35%). Transfer {abs(s['transfer_to_sleeve']):.1%} "
                     f"of the portfolio {way}, back to 30%.")
        else:
            L.append(f"Sleeve at {s['share']:.1%} of the total: inside 25%–35%, no transfer.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--date", help="evaluate at this day's close (YYYY-MM-DD); default: last trading day")
    ap.add_argument("--share", type=float, help="current M4UX value ÷ total portfolio value (e.g. 0.34)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    C = b4.download(tickers=TICKERS)
    if a.date:
        C = C.loc[:a.date]  # nothing after the requested day enters the calculation
    D = decide(C)
    if D["W"].empty:
        sys.exit(f"No valid days up to {a.date} (decisions are valid from {b4.VALID_FROM}).")
    d = D["W"].index[-1]
    if a.date and d.date() != pd.Timestamp(a.date).date():
        print(f"(no trading session on {a.date}: using the last previous session, {d.date()})", file=sys.stderr)
    r = day(D, d, a.share)
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else text(r))


if __name__ == "__main__":
    main()
