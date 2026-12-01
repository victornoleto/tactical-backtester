"""Downloads (or redoes) the 15:45 ET price of a list of tickers: Alpaca 15-min bars.

    python -m scripts.data.fetch_intraday                 # only the missing ones, for all the strategies in SPECS
    python -m scripts.data.fetch_intraday --refresh       # redoes all (necessary after fixing short sessions)
    python -m scripts.data.fetch_intraday TQQQ UPRO

Uses the .env credentials (the same as tbt/ohlc.py). Cache: data/intraday/<TICKER>_near_close.csv
"""
from __future__ import annotations

import argparse
import time

from tbt.intraday import CACHE, near_close


def all_tickers() -> list[str]:
    from scripts.robust.robustness import SPECS, Spec

    out = set()
    for sp in SPECS.values():
        out |= Spec(sp["ids"], remap=sp.get("remap")).tickers()
    return sorted(out | {"QQQ", "SPY"})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("tickers", nargs="*")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    for t in a.tickers or all_tickers():
        p = CACHE / f"{t}_near_close.csv"
        if p.exists() and not a.refresh:
            continue
        t0 = time.time()
        for attempt in range(4):
            try:
                s = near_close(t, refresh=True)
                print(f"{t}: {len(s)} days,  {s.index[0].date()} → {s.index[-1].date()} ({time.time() - t0:.0f}s)", flush=True)
                break
            except Exception as e:  # noqa: BLE001
                print(f"{t}: attempt {attempt + 1} failed: {type(e).__name__}: {str(e)[:100]}", flush=True)
                time.sleep(15 * (attempt + 1))


if __name__ == "__main__":
    main()
