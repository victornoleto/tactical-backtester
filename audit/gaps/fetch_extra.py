"""The ONLY audit script that uses the network (authorized by the user). Writes only to audit/data/.

    REVIEW_ALLOW_NET=1 python -m audit.gaps.fetch_extra

- PTAX (sell-side dollar, SGS series 1 of the Central Bank) -> audit/data/ptax.csv
- yfinance: prices NOT adjusted for dividends, dividends and splits -> audit/data/yf/<TICKER>.csv
Does not call Composer, testfol.io or Alpaca; does not read the .env; sends no user data.
"""
import json
import os
import urllib.request
from pathlib import Path

os.environ["REVIEW_ALLOW_NET"] = "1"
from audit.infra._common import ROOT, pd  # noqa: E402

DATA = ROOT / "audit" / "data"
TICKERS = ["SPY", "QQQ", "QLD", "TQQQ", "PSQ", "QID", "SHY", "BIL", "SHV", "BSV", "BND", "IEF", "TLT", "GLD", "SMH", "USD",
           "SSO", "QQQM", "SPLG", "SPYM", "SGOV", "CSPX.L", "CNDX.L", "EQQQ.L", "IB01.L", "VUAA.L"]


def ptax():
    out = []
    for a, b in (("01/01/2000", "31/12/2009"), ("01/01/2010", "31/12/2019"), ("01/01/2020", "31/12/2026")):
        url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados?formato=json&dataInicial={a}&dataFinal={b}"
        req = urllib.request.Request(url, headers={"user-agent": "python-urllib", "accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out += json.load(r)
    df = pd.DataFrame(out)
    df["date"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["ptax_venda"] = df["valor"].astype(float)
    df = df[["date", "ptax_venda"]].drop_duplicates("date").set_index("date").sort_index()
    df.to_csv(DATA / "ptax.csv")
    print(f"PTAX: {len(df)} days, {df.index[0].date()} → {df.index[-1].date()}, last {df.ptax_venda.iloc[-1]:.4f}")


def yf_all():
    import yfinance as yf
    (DATA / "yf").mkdir(parents=True, exist_ok=True)
    for t in TICKERS:
        try:
            df = yf.Ticker(t).history(period="max", auto_adjust=False, actions=True)
            if df.empty:
                print(f"{t}: empty")
                continue
            df.index = pd.DatetimeIndex(df.index.tz_localize(None) if df.index.tz else df.index).normalize()
            df.index.name = "date"
            df = df.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Adj Close": "adj_close",
                                    "Volume": "volume", "Dividends": "div", "Stock Splits": "split"})
            df[[c for c in ("open", "high", "low", "close", "adj_close", "volume", "div", "split") if c in df]].to_csv(
                DATA / "yf" / f"{t}.csv")
            print(f"{t}: {len(df)} days since {df.index[0].date()} · dividends {int((df['div'] > 0).sum())} · "
                  f"splits {df.loc[df['split'] > 0, 'split'].round(3).tolist()} · close {df['close'].iloc[-1]:.2f}")
        except Exception as e:  # noqa: BLE001
            print(f"{t}: ERROR {type(e).__name__}: {str(e)[:100]}")


if __name__ == "__main__":
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        ptax()
    except Exception as e:  # noqa: BLE001
        print("PTAX failed:", type(e).__name__, str(e)[:200])
    yf_all()
