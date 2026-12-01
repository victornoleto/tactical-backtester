"""Daily adjusted OHLC data (splits + dividends).

Sources:
- Alpaca (primary, from 2016 onward): needs ALPACA_API_KEY_ID / ALPACA_API_SECRET_KEY
  in the .env file at the project root or in environment variables.
- yfinance (history before 2016, or everything if there are no Alpaca credentials).

The yfinance series is rescaled to match the Alpaca one on the first common day.
`splice_report()` measures the agreement between the sources over the overlapping period.
Cache: data/ohlc/<TICKER>.csv. Use refresh=True to download again.

Adjusted prices embed dividends (so the tax on dividends enters as capital gain)
and everything is computed in USD. For the full scenarios this module has: `load_raw`/`real_panels`
(actual share price, cash dividends and splits, from yfinance), `load_ptax` (BRL/USD from the
Central Bank, to compute the tax in reais), `risk_free` (T-bill) and `suspect_tickers` (data with absurd jumps).

Panels: use `load_panels` + `trim_panels` (or `prepare`) to compute indicators with the full
history of each ticker and only then cut at the common start.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "ohlc"
FIELDS = ["open", "high", "low", "close", "volume"]
ALPACA_START = "2016-01-01"


# ---------------------------------------------------------------- credentials
def _env() -> dict:
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("ALPACA_API_KEY_ID", "ALPACA_API_SECRET_KEY"):
        env.setdefault(k, os.environ.get(k, ""))
    return env


def has_alpaca() -> bool:
    e = _env()
    return bool(e.get("ALPACA_API_KEY_ID") and e.get("ALPACA_API_SECRET_KEY"))


# ---------------------------------------------------------------- sources
def fetch_yf(ticker: str) -> pd.DataFrame:
    import yfinance as yf

    df = yf.Ticker(ticker).history(period="max", auto_adjust=True, actions=False)
    if df.empty:
        raise ValueError(f"yfinance has no data for {ticker}")
    df.index = pd.DatetimeIndex(df.index.tz_localize(None) if df.index.tz else df.index).normalize()
    df.index.name = "date"
    df = df.rename(columns=str.lower)[FIELDS].astype(float)
    return df[(df["close"] > 0)]


def fetch_alpaca(tickers: list[str], start: str = ALPACA_START, feed: str = "sip") -> dict[str, pd.DataFrame]:
    e = _env()
    headers = {"APCA-API-KEY-ID": e["ALPACA_API_KEY_ID"], "APCA-API-SECRET-KEY": e["ALPACA_API_SECRET_KEY"]}
    out: dict[str, list] = {t: [] for t in tickers}
    token = None
    while True:
        q = {"symbols": ",".join(tickers), "timeframe": "1Day", "adjustment": "all", "feed": feed,
             "start": start, "limit": 10000}
        if token:
            q["page_token"] = token
        url = "https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(q)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                d = json.load(r)
        except urllib.error.HTTPError as ex:
            if feed == "sip" and ex.code in (403, 422):
                warnings.warn("Alpaca: SIP feed not available on the plan; using IEX (single-exchange prices)")
                return fetch_alpaca(tickers, start, feed="iex")
            raise
        for t, bars in (d.get("bars") or {}).items():
            out[t].extend(bars)
        token = d.get("next_page_token")
        if not token:
            break
        time.sleep(0.3)
    res = {}
    for t, bars in out.items():
        if not bars:
            continue
        df = pd.DataFrame(bars).rename(columns={"t": "date", "o": "open", "h": "high", "l": "low", "c": "close",
                                                "v": "volume"})
        df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
        res[t] = df.set_index("date")[FIELDS].astype(float).sort_index()
    return res


def splice(old: pd.DataFrame, new: pd.DataFrame | None) -> pd.DataFrame:
    """Uses `new` (Alpaca) where it exists and `old` (yfinance) rescaled before that."""
    if new is None or new.empty:
        return old
    common = old.index.intersection(new.index)
    if len(common) == 0:
        return pd.concat([old[old.index < new.index[0]], new])
    k = new.loc[common[0], "close"] / old.loc[common[0], "close"]
    head = old[old.index < new.index[0]].copy()
    head[["open", "high", "low", "close"]] *= k
    return pd.concat([head, new])


def splice_report(old: pd.DataFrame, new: pd.DataFrame) -> dict:
    """Agreement between the sources over the common period."""
    c = old.index.intersection(new.index)
    if len(c) < 20:
        return {"overlap_days": len(c)}
    o, n = old.loc[c], new.loc[c]
    rc_o, rc_n = o.close.pct_change().dropna(), n.close.pct_change().dropna()
    io_o, io_n = (o.close / o.open - 1), (n.close / n.open - 1)
    gap_o, gap_n = (o.open / o.close.shift() - 1).dropna(), (n.open / n.close.shift() - 1).dropna()
    return {
        "overlap_days": len(c),
        "corr_close": rc_o.corr(rc_n),
        "corr_intraday": io_o.corr(io_n),
        "corr_gap": gap_o.corr(gap_n),
        "mad_close_bps": float((rc_o - rc_n).abs().median() * 1e4),
        "mad_open_gap_bps": float((gap_o - gap_n).abs().median() * 1e4),
    }


# ---------------------------------------------------------------- main API
def load_ohlc(tickers, refresh: bool = False, verbose: bool = True) -> dict[str, pd.DataFrame]:
    """Dict ticker -> DataFrame [open, high, low, close, volume], cached on disk."""
    CACHE.mkdir(parents=True, exist_ok=True)
    tickers = sorted(set(tickers))
    todo = [t for t in tickers if refresh or not (CACHE / f"{t}.csv").exists()]
    if todo:
        alp = {}
        if has_alpaca():
            at = [t for t in todo if "-" not in t]      # share classes (BRK-B) only on yfinance
            for i in range(0, len(at), 50):
                alp.update(fetch_alpaca(at[i:i + 50]))
        elif verbose:
            print("Alpaca without credentials (.env): using yfinance only")
        for t in todo:
            yfd = fetch_yf(t)
            df = splice(yfd, alp.get(t))
            df.to_csv(CACHE / f"{t}.csv")
            q = quality(df)
            if q["jumps"] or q["dup_dates"]:
                warnings.warn(f"{t}: suspicious data ({q['jumps']} days with |return| > 100%, "
                              f"{q['dup_dates']} duplicate dates); check before using")
            if t in alp and verbose:
                rep = splice_report(yfd, alp[t])
                print(f"{t}: splice yfinance->Alpaca at {alp[t].index[0].date()} | "
                      f"corr close {rep.get('corr_close', np.nan):.4f} gap {rep.get('corr_gap', np.nan):.4f}")
    return {t: pd.read_csv(CACHE / f"{t}.csv", index_col="date", parse_dates=True) for t in tickers}


def panel(data: dict[str, pd.DataFrame], field: str = "close") -> pd.DataFrame:
    """Wide DataFrame (dates × tickers) of one field."""
    return pd.DataFrame({t: d[field] for t, d in data.items()}).sort_index()


# ---------------------------------------------------------------- panels for strategies
def load_panels(tickers, verbose: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp]:
    """(close, open, first): FULL panels (each ticker from its own start) and the first day
    on which all tickers have a price.

    Compute the indicators/weights on the full panel and only then cut at `first`
    (`trim_panels`). Cutting before makes every indicator restart from zero at the common start, even for
    tickers with years of history; Composer does not do that (each indicator uses the history of its
    own ticker), and the reproduction of the first year of each backtest drops from 98% to 78%."""
    data = load_ohlc(tickers, verbose=verbose)
    C, O = panel(data, "close"), panel(data, "open")
    return C, O, C.notna().all(axis=1).idxmax()


def trim_panels(first, *frames):
    """Cuts each DataFrame/Series at `first` (use AFTER computing the weights)."""
    out = tuple(f.loc[first:] for f in frames)
    return out[0] if len(out) == 1 else out


def prepare(weight_fn, tickers, extra=(), verbose: bool = False):
    """Shortcut: (W, O, C) already cut at the common start, with the weights computed on the full history.
    `weight_fn(C)` returns the target weights; `extra` are additional tickers in the panel (e.g. benchmark)."""
    C, O, first = load_panels(set(tickers) | set(extra), verbose=verbose)
    W = weight_fn(C).loc[first:]
    return W, O.loc[first:], C.loc[first:]


# ---------------------------------------------------------------- data quality
def quality(df: pd.DataFrame) -> dict:
    """Problems of an OHLC series: absurd jumps, duplicate dates, holes, open outside [low, high]."""
    c = df["close"]
    r = c.pct_change()
    valid = c.loc[c.first_valid_index():] if c.notna().any() else c
    bad_o = ((df["open"] > df["high"] * 1.0001) | (df["open"] < df["low"] * 0.9999)) if {"high", "low"} <= set(df) else c * 0 > 1
    return {"max_abs_ret": float(r.abs().max()) if len(r) > 1 else 0.0,
            "jumps": int((r.abs() > 1.0).sum()),               # |daily return| > 100%
            "dup_dates": int(df.index.duplicated().sum()),
            "holes": int(valid.isna().sum()),
            "open_outside_range": int(bad_o.sum())}


def suspect_tickers(refresh: bool = False) -> dict[str, dict]:
    """Cached tickers with |daily return| > 100% on some day (company change on the same ticker or
    unadjusted reverse split) or duplicate dates. Result cached in data/ohlc_suspect.json."""
    p = ROOT / "data" / "ohlc_suspect.json"
    if p.exists() and not refresh:
        return json.loads(p.read_text(encoding="utf-8"))
    out = {}
    for f in sorted(CACHE.glob("*.csv")):
        q = quality(pd.read_csv(f, index_col="date", parse_dates=True))
        if q["jumps"] or q["dup_dates"]:
            out[f.stem] = q
    p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


# ---------------------------------------------------------------- risk-free rate
# 3-month T-bill, approximate annual average, for dates before BIL (05/30/2007)
_PRE_BIL = {2002: 0.016, 2003: 0.010, 2004: 0.014, 2005: 0.032, 2006: 0.047, 2007: 0.047}


def risk_free(index: pd.DatetimeIndex) -> pd.Series:
    """Daily return of the risk-free asset: BIL (1-3 month T-bill) since 2007; before that, the
    annual average of the 3-month T-bill."""
    bil = load_ohlc(["BIL"], verbose=False)["BIL"]["close"].pct_change()
    rf = bil.reindex(index)
    pre = pd.Series([(1 + _PRE_BIL.get(d.year, 0.03)) ** (1 / 252) - 1 for d in index], index=index)
    return rf.where(rf.notna(), pre)


# ---------------------------------------------------------------- actual prices, dividends, splits, PTAX
RAW = ROOT / "data" / "raw"


def load_raw(tickers, refresh: bool = False) -> dict[str, pd.DataFrame]:
    """yfinance WITHOUT dividend adjustment: open/high/low/close (split-adjusted only), `div`
    (dividend per share on the ex date) and `split`. Cache in data/raw/<TICKER>.csv.
    Used for whole shares (actual share price), cash dividends and withholding tax."""
    RAW.mkdir(parents=True, exist_ok=True)
    out = {}
    for t in sorted(set(tickers)):
        p = RAW / f"{t}.csv"
        if refresh or not p.exists():
            import yfinance as yf

            df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
            if df.empty:
                raise ValueError(f"yfinance has no data for {t}")
            df.index = pd.DatetimeIndex(df.index.tz_localize(None) if df.index.tz else df.index).normalize()
            df.index.name = "date"
            df = df.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close",
                                    "Adj Close": "adj_close", "Volume": "volume", "Dividends": "div",
                                    "Stock Splits": "split"})
            df[[c for c in ("open", "high", "low", "close", "adj_close", "volume", "div", "split") if c in df]].to_csv(p)
        out[t] = pd.read_csv(p, index_col="date", parse_dates=True)
    return out


def real_panels(tickers, index: pd.DatetimeIndex, refresh: bool = False):
    """(close, open, dividends, lots) actual on the `index` calendar.

    lot[t] = product of the splits AFTER t: one real share at t equals `lot` shares on the
    current price scale. Pass `lots=lot` to `tbt.sim.simulate` to trade whole shares only."""
    raw = load_raw(tickers, refresh=refresh)
    C, O, D, L = {}, {}, {}, {}
    for t, d in raw.items():
        C[t], O[t], D[t] = d["close"], d["open"], d["div"]
        f = d["split"].where(d["split"] > 0, 1.0)
        L[t] = f[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    mk = lambda x: pd.DataFrame(x).reindex(index)  # noqa: E731
    return mk(C), mk(O), mk(D).fillna(0.0), mk(L).ffill().bfill()


def load_ptax(refresh: bool = False) -> pd.Series:
    """PTAX sell rate (BRL per USD), SGS series 1 of the Central Bank. Cache in data/ptax.csv."""
    p = ROOT / "data" / "ptax.csv"
    if refresh or not p.exists():
        rows = []
        end = pd.Timestamp.today().year
        for a in range(2000, end + 1, 10):
            url = (f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados?formato=json"
                   f"&dataInicial=01/01/{a}&dataFinal=31/12/{min(a + 9, end)}")
            req = urllib.request.Request(url, headers={"user-agent": "python-urllib", "accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                rows += json.load(r)
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
        df["ptax_venda"] = df["valor"].astype(float)
        df[["date", "ptax_venda"]].drop_duplicates("date").set_index("date").sort_index().to_csv(p)
    return pd.read_csv(p, index_col="date", parse_dates=True)["ptax_venda"]
