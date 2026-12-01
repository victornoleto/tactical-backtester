"""Long simulated index series and real-ETF series from testfol.io (public API, no login).

    uv run python -m scripts.data.testfolio_index sim    # data/prices.csv, data/stats_testfolio.csv, data/testfolio_raw.json
    uv run python -m scripts.data.testfolio_index etf    # data/composer/etf_prices.csv

`sim`: one request with four single-asset portfolios (SPYSIM, QQQSIM, QLDSIM, TQQQSIM), daily total-return
value of 10,000 invested, 1986 onwards. `etf`: the real ETFs used to check the Composer interpreter, in groups of
at most five portfolios per request (testfol.io cuts every request at its shortest ticker, so each group starts
at 10,000 on its own first date), outer-joined by date.
Only tickers are sent; nothing about the user.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
URL = "https://testfol.io/api/backtest"
SIM = {"SPYSIM": "SPY", "QQQSIM": "QQQ", "QLDSIM": "QLD", "TQQQSIM": "TQQQ"}
ETF_GROUPS = [["SPY", "QQQ", "TLT", "GLD", "IEF"], ["QLD", "PSQ", "QID", "SMH"], ["BSV", "SHV", "USD"]]


def backtest(tickers: list[str]) -> dict:
    """Raw testfol.io response for one 100% portfolio per ticker."""
    body = {"start_date": "1800-01-01", "end_date": "2100-01-01", "start_val": 10000, "adj_inflation": False,
            "cashflow": 0, "cashflow_freq": "Yearly", "rolling_window": 60,
            "backtests": [{"invest_dividends": True, "rebalance_freq": "Yearly", "allocation": {t: 100}, "drag": 0,
                           "absolute_dev": 0, "relative_dev": 0} for t in tickers]}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Referer": "https://testfol.io/", "User-Agent": "Mozilla/5.0"})
    return json.load(urllib.request.urlopen(req, timeout=180))


def history(d: dict, names: list[str]) -> pd.DataFrame:
    """`charts.history` = [timestamps in seconds, one value series per portfolio]."""
    ts, *vals = d["charts"]["history"]
    df = pd.DataFrame(dict(zip(names, vals)), index=pd.to_datetime(ts, unit="s").normalize())
    df.index.name = "date"
    return df[~df.index.duplicated()]


def cmd_sim() -> None:
    d = backtest(list(SIM))
    (DATA / "testfolio_raw.json").write_text(json.dumps(d))
    history(d, list(SIM.values())).to_csv(DATA / "prices.csv")
    stats = pd.DataFrame(d["stats"], index=list(SIM.values())).T
    stats.index.name = "metric"
    stats.to_csv(DATA / "stats_testfolio.csv")
    print(f"prices.csv: {len(stats.columns)} series, {d['start_date']} → {d['end_date']}")


def cmd_etf() -> None:
    parts = []
    for g in ETF_GROUPS:
        parts.append(history(backtest(g), g))
        time.sleep(3)
    df = pd.concat(parts, axis=1).sort_index()
    (DATA / "composer").mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA / "composer" / "etf_prices.csv")
    print(f"etf_prices.csv: {df.shape[1]} ETFs, {df.index[0].date()} → {df.index[-1].date()}")


if __name__ == "__main__":
    {"sim": cmd_sim, "etf": cmd_etf}[sys.argv[1] if len(sys.argv) > 1 else "sim"]()
