"""Is execution at the close viable? Signal with the 15:45 ET price → MOC order at the close.

    python -m scripts.robust.near_close                       # shortlist + Blend 4
    python -m scripts.robust.near_close fdn_xlu blend3x_a     # any key of scripts.robust.robustness.SPECS

Compares, from 2016 onward (start of the Alpaca intraday bars):
  ideal      : signal at the close and execution at the same close (what Composer shows)
  15:45 → MOC: signal with the 15:45 price (actual history + current price), execution at the close
  close→open : signal at the close, execution at the next open (manual, unhurried)

The 15:45 signal uses the full history of each ticker and swaps only the day's price. (The previous
version recomputed the indicators over a 700-bar window; long RSIs do not converge in that window
and part of the "days with a different signal" was just missing warm-up.)
The 15:45 weights of each symphony are cached in data/intraday/w1545_<id>.csv.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from tbt.composer import Symphony
from tbt.intraday import CACHE, near_close
from tbt.ohlc import load_panels
from tbt.sim import simulate
from scripts.robust.robustness import SPECS, D, Spec, prepare

START = "2016-03-01"
LOOKBACK = 3000     # bars: the seed weight of a 200-day RSI after 3,000 bars is 3e-7


def w1545_symphony(sid: str, refresh: bool = False) -> pd.DataFrame:
    """For each day t >= START: symphony weights computed with closes up to t-1 + the 15:45 price of t."""
    sym = Symphony.load(D / f"{sid}_symphony.json")
    tick = sorted(sym.tickers())
    Cf, _, _ = load_panels(tick)
    N = pd.DataFrame({t: near_close(t) for t in tick}).reindex(Cf.index)
    idx = Cf.index
    p = CACHE / f"w1545_{sid}.csv"
    if p.exists() and not refresh:
        old = pd.read_csv(p, index_col=0, parse_dates=True)
        if len(old) and old.index[-1] == idx[-1]:
            return old
    i0 = idx.get_loc(Cf.loc[START:].index[0])
    rows = {}
    for i in range(i0, len(idx)):
        win = Cf.iloc[max(0, i + 1 - LOOKBACK):i + 1].copy()
        live = N.iloc[i]
        win.iloc[-1] = live.where(live.notna(), win.iloc[-1])
        rows[idx[i]] = sym.weights(win).iloc[-1]
    out = pd.DataFrame(rows).T.fillna(0.0)
    out.index.name = "date"
    out.to_csv(p)
    return out


def w1545(key: str) -> pd.DataFrame:
    """15:45 weights of a SPECS strategy (average of the symphonies, with the asset swap, if any)."""
    sd = SPECS[key]
    spec = Spec(sd["ids"], remap=sd.get("remap"))
    out = None
    for sid in sd["ids"]:
        w = w1545_symphony(sid) / len(sd["ids"])
        out = w if out is None else out.add(w, fill_value=0.0)
    return spec.apply_remap(out.fillna(0.0))


def three_modes(key: str, start: str = START, cost_bps: float = 5.0, **sim_kw) -> dict:
    """Simulations in the three execution modes, over the same window. Also returns the fraction of days on which the
    15:45 target differs from the close target."""
    p = prepare(key)
    W15 = w1545(key).reindex(columns=p.W.columns, fill_value=0.0)
    Wd = p.W.reindex(W15.index)
    diff = (W15 - Wd).abs().sum(axis=1) > 0.05
    kw = dict(start=start, cost_bps=cost_bps, **sim_kw)
    moc = dict(exec="close", rebalance="threshold", min_change=1e-9)
    name = p.name
    return {"p": p, "W1545": W15, "diff": diff,
            "ideal": simulate(p.W, p.O, p.C, name=f"{name} | ideal (close→close)", **moc, **kw),
            "moc": simulate(W15, p.O, p.C, name=f"{name} | 15:45→MOC", **moc, **kw),
            "open": simulate(p.W, p.O, p.C, exec="next_open", name=f"{name} | close→open", **kw)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("keys", nargs="*", default=["qqq_2007", "qld_ftlt", "pop_bot", "beat_v2", "simple_sp500", "blend"])
    ap.add_argument("--start", default=START)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", default="output/robust/near_close.csv")
    a = ap.parse_args(argv)
    sids = list(dict.fromkeys(s for k in a.keys for s in SPECS[k]["ids"]))
    with ProcessPoolExecutor(min(a.jobs, len(sids))) as ex:     # fills the cache of the 15:45 weights
        list(ex.map(w1545_symphony, sids))
    rows = []
    for key in a.keys:
        r = three_modes(key, a.start)
        yrs = (r["ideal"].gross.equity.index[-1] - r["ideal"].gross.equity.index[0]).days / 365.25
        row = {"key": key, "strategy": SPECS[key]["name"], "days with a different signal": float(r["diff"].mean()),
               "days/year with a different signal": float(r["diff"].sum() / yrs)}
        for m, lab in (("ideal", "ideal"), ("moc", "15:45→MOC"), ("open", "close→open")):
            g, n = r[m].stats("gross"), r[m].stats("net")
            row.update({f"{lab}: CAGR": g["cagr"], f"{lab}: CAGR after tax (liq.)": n["cagr_liq"], f"{lab}: Sharpe": g["sharpe"],
                        f"{lab}: Max DD": g["max_dd"], f"{lab}: turns/year": g["rotations_yr"]})
        rows.append(row)
        print(f"{row['strategy'][:28]:28s} ideal {row['ideal: CAGR']:.1%} ({row['ideal: CAGR after tax (liq.)']:.1%}) · "
              f"15:45→MOC {row['15:45→MOC: CAGR']:.1%} ({row['15:45→MOC: CAGR after tax (liq.)']:.1%}) · "
              f"open {row['close→open: CAGR']:.1%} ({row['close→open: CAGR after tax (liq.)']:.1%}) · "
              f"different signal on {row['days with a different signal']:.1%} of days", flush=True)
    p = prepare(a.keys[0])
    bh = simulate(pd.DataFrame({"QQQ": 1.0}, index=p.C.index), p.O, p.C, exec="close", cost_bps=0, start=a.start)
    g, n = bh.stats("gross"), bh.stats("net")
    rows.append({"key": "bh_qqq", "strategy": "B&H QQQ", "ideal: CAGR": g["cagr"], "ideal: CAGR after tax (liq.)": n["cagr_liq"],
                 "ideal: Sharpe": g["sharpe"], "ideal: Max DD": g["max_dd"]})
    print(f"B&H QQQ {g['cagr']:.1%} ({n['cagr_liq']:.1%} liquidated after tax)")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(a.out, index=False)


if __name__ == "__main__":
    main()
