"""Downloads daily total-return series from testfol.io (one per request) and stores them in data/testfolio/<name>.csv.

    uv run python -m scripts.data.testfolio              # downloads what is missing from the default list
    uv run python -m scripts.data.testfolio GLDSIM 'QQQSIM?L=-1'

Sends no user data: only the requested ticker. One call per series, with a pause between them.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

DIR = Path("data/testfolio")
URL = "https://testfol.io/api/backtest"
DEFAULT = ["CASHX", "SHYSIM", "IEISIM", "IEFSIM", "TLTSIM", "ZROZSIM", "TMFSIM", "BNDSIM", "TIPSIM", "GLDSIM",
          "UUPSIM", "GSGSIM", "DBMFSIM", "KMLMSIM", "BTALSIM", "XLPSIM", "XLUSIM", "SPYSIM", "QQQSIM", "QLDSIM",
          "TQQQSIM", "SSOSIM", "XLKSIM", "TECLSIM", "SOXLSIM", "GDESIM", "RSSTSIM", "XLKSIM?L=2"]


def file_path(t: str) -> Path:
    return DIR / (re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_") + ".csv")


def fetch_series(t: str) -> pd.Series:
    body = {"start_date": "1800-01-01", "end_date": "2100-01-01", "start_val": 10000, "adj_inflation": False,
            "cashflow": 0, "cashflow_freq": "Yearly", "rolling_window": 60,
            "backtests": [{"invest_dividends": True, "rebalance_freq": "Yearly", "allocation": {t: 100}, "drag": 0,
                           "absolute_dev": 0, "relative_dev": 0}]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Referer": "https://testfol.io/", "User-Agent": "Mozilla/5.0"})
    d = json.load(urllib.request.urlopen(req, timeout=120))
    ts, v = d["charts"]["history"][:2]
    s = pd.Series(v, index=pd.to_datetime(ts, unit="s").normalize(), name=t, dtype=float)
    return s[~s.index.duplicated()]


def series(t: str, download: bool = False) -> pd.Series:
    """Series from the cache (value of 10,000 invested, total return). Only downloads if `download`."""
    f = file_path(t)
    if not f.exists():
        if not download:
            raise FileNotFoundError(f"{f}: run `python -m scripts.data.testfolio '{t}'`")
        DIR.mkdir(parents=True, exist_ok=True)
        fetch_series(t).to_csv(f, header=True, index_label="date")
        time.sleep(3)
    return pd.read_csv(f, index_col=0, parse_dates=True).iloc[:, 0]


if __name__ == "__main__":
    for t in sys.argv[1:] or DEFAULT:
        try:
            s = series(t, download=True)
            print(f"{t:14s} {s.index[0].date()} → {s.index[-1].date()}  {len(s)} days")
        except Exception as e:                                   # noqa: BLE001
            print(f"{t:14s} FAILED: {e}")
