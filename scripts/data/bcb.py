"""Central Bank series (SGS), cached in data/bcb/sgs_<code>.csv. Public API; sends no user data.

    uv run python -m scripts.data.bcb            # downloads the series used in the Brazilian study
Codes: 1 = PTAX sell-side dollar; 12 = CDI (% per day); 433 = IPCA (% per month); 12466 = IMA-B; 12467 = IMA-B 5; 12468 = IMA-B 5+.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

DIR = Path("data/bcb")
DEFAULT = {1: "PTAX sell", 12: "CDI % p.d.", 433: "IPCA % p.m.", 12466: "IMA-B", 12467: "IMA-B 5", 12468: "IMA-B 5+"}


def sgs(code: int, download: bool = False) -> pd.Series:
    f = DIR / f"sgs_{code}.csv"
    if not f.exists():
        if not download:
            raise FileNotFoundError(f"{f}: run `python -m scripts.data.bcb`")
        DIR.mkdir(parents=True, exist_ok=True)
        out = []
        for y in range(1986, 2027, 10):                        # the API limits daily series to 10-year windows
            url = (f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados?formato=json"
                   f"&dataInicial=01/01/{y}&dataFinal=31/12/{min(y + 9, 2026)}")
            req = urllib.request.Request(url, headers={"user-agent": "python-urllib", "accept": "application/json"})
            try:
                out += json.load(urllib.request.urlopen(req, timeout=60))
            except Exception as e:                             # noqa: BLE001  (a window without data returns 404)
                print(f"  {code} {y}: {e}")
            time.sleep(1)
        d = pd.DataFrame(out)
        d["date"] = pd.to_datetime(d["data"], format="%d/%m/%Y")
        d["v"] = d["valor"].astype(float)
        d[["date", "v"]].drop_duplicates("date").set_index("date").sort_index().to_csv(f)
    return pd.read_csv(f, index_col=0, parse_dates=True)["v"]


if __name__ == "__main__":
    for c in [int(x) for x in sys.argv[1:]] or DEFAULT:
        s = sgs(c, download=True)
        print(f"{c:6d} {DEFAULT.get(c, ''):12s} {s.index[0].date()} → {s.index[-1].date()}  {len(s)} obs  first {s.iloc[0]:.4f}  last {s.iloc[-1]:.4f}")
