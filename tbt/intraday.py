""""Near-close" price (15 min before the close) from Alpaca 15-min bars.

Used to test realistic execution at the close: the signal is computed with the 15:45 ET price
(or 15 min before the end on short sessions) and the MOC order is executed at the official close.
Cache: data/intraday/<TICKER>_near_close.csv
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

from tbt.ohlc import ROOT, _env

CACHE = ROOT / "data" / "intraday"


def _fetch_15min(ticker: str, start: str = "2016-01-01") -> pd.DataFrame:
    e = _env()
    headers = {"APCA-API-KEY-ID": e["ALPACA_API_KEY_ID"], "APCA-API-SECRET-KEY": e["ALPACA_API_SECRET_KEY"]}
    rows, token = [], None
    while True:
        q = {"symbols": ticker, "timeframe": "15Min", "adjustment": "all", "feed": "sip", "start": start,
             "limit": 10000}
        if token:
            q["page_token"] = token
        url = "https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q)
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
            d = json.load(r)
        rows += (d.get("bars") or {}).get(ticker, [])
        token = d.get("next_page_token")
        if not token:
            break
        time.sleep(0.25)
    df = pd.DataFrame(rows)
    df["t"] = pd.to_datetime(df["t"]).dt.tz_convert("America/New_York")
    return df


def early_close_days(first_year: int = 2010, last_year: int | None = None) -> pd.DatetimeIndex:
    """Short NYSE/Nasdaq sessions (close at 13:00 ET): day after Thanksgiving, Christmas Eve
    on a weekday and July 3 when July 4 falls Tuesday to Friday."""
    last_year = last_year or pd.Timestamp.today().year + 1
    out = []
    for y in range(first_year, last_year + 1):
        nov = pd.date_range(f"{y}-11-01", f"{y}-11-30")
        out.append(nov[nov.dayofweek == 3][3] + pd.Timedelta(days=1))          # Friday after the 4th Thursday
        xmas_eve = pd.Timestamp(f"{y}-12-24")
        if xmas_eve.weekday() < 4:                                              # Mon to Thu (on Friday the holiday is observed)
            out.append(xmas_eve)
        jul3 = pd.Timestamp(f"{y}-07-03")
        if jul3.weekday() < 4:                                                  # Mon to Thu
            out.append(jul3)
    return pd.DatetimeIndex(sorted(out))


def near_close(ticker: str, refresh: bool = False) -> pd.Series:
    """Daily series with the price ~15 min before the regular close (adjusted).

    On a short session (closes at 13:00 ET) it uses the bar ending at 12:45; the bars between 13:00 and
    16:00 on those days are after-hours and cannot enter the signal."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{ticker}_near_close.csv"
    if p.exists() and not refresh:
        return pd.read_csv(p, index_col="date", parse_dates=True)["near_close"]
    df = _fetch_15min(ticker)
    df["date"] = df["t"].dt.tz_localize(None).dt.normalize()
    tm = df["t"].dt.hour * 60 + df["t"].dt.minute
    end = pd.Series(16 * 60, index=df.index).where(~df["date"].isin(early_close_days()), 13 * 60)
    reg = df[(tm >= 9 * 60 + 30) & (tm < end)].copy()
    # second-to-last regular bar of the day: closes 15 min before the end of the session (15:45 on a normal day)
    out = reg.groupby("date").apply(lambda g: g.sort_values("t")["c"].iloc[-2] if len(g) >= 2 else float("nan"),
                                    include_groups=False)
    out.name = "near_close"
    out.index.name = "date"
    out.to_csv(p)
    return out
