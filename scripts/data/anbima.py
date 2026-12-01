"""ANBIMA's IMA-B, IMA-B 5 and IMA-B 5+ (public summary table, one date per request), cached in data/anbima/.

The Central Bank stopped republishing the IMA on 05/22/2023 (SGS 12466/7/8). The following stretch comes from here, sampled
every Friday; between two samples the index is interpolated (constant daily return within the week).

    uv run python -m scripts.data.anbima
"""
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.data.bcb import sgs

DIR = Path("data/anbima")
URL = "https://www.anbima.com.br/informacoes/ima/ima-sh-down.asp"
SGS = {"IMA-B": 12466, "IMA-B 5": 12467, "IMA-B 5+": 12468}


def day(d: pd.Timestamp) -> dict:
    f = DIR / f"{d:%Y%m%d}.csv"
    if not f.exists():
        body = urllib.parse.urlencode({"Tipo": "", "DataRef": "", "Pai": "ima", "escolha": "2", "Idioma": "PT", "saida": "csv",
                                       "Dt_Ref_Ver": f"{d:%Y%m%d}", "Dt_Ref": f"{d:%d/%m/%Y}"}).encode()
        req = urllib.request.Request(URL, data=body, headers={"User-Agent": "Mozilla/5.0"})
        f.write_bytes(urllib.request.urlopen(req, timeout=60).read())
        time.sleep(0.4)
    out = {}
    for ln in f.read_text(encoding="latin1").splitlines():
        p = ln.split(";")
        if len(p) > 3 and p[0] in SGS:
            out[p[0]] = (pd.to_datetime(p[1], format="%d/%m/%Y"), float(p[2].replace(".", "").replace(",", ".")))
    return out


def download():
    DIR.mkdir(parents=True, exist_ok=True)
    rows = {}
    for d in pd.date_range("2023-05-19", "2026-11-27", freq="W-FRI"):
        try:
            for k, (ref, v) in day(d).items():
                rows.setdefault(ref, {})[k] = v
        except Exception as e:                                  # noqa: BLE001
            print(d.date(), "failed:", e)
    pd.DataFrame(rows).T.sort_index().to_csv(DIR / "ima_semanal.csv", index_label="date")


def ima(name: str = "IMA-B") -> pd.Series:
    """Daily series: BCB until 05/22/2023 and ANBIMA (weekly, interpolated in log) afterwards."""
    a = sgs(SGS[name])
    w = pd.read_csv(DIR / "ima_semanal.csv", index_col=0, parse_dates=True)[name].dropna()
    s = pd.concat([a, w[w.index > a.index[-1]]])
    s = s.reindex(pd.bdate_range(s.index[0], s.index[-1]).union(s.index))
    return np.exp(np.log(s).interpolate(method="time"))


if __name__ == "__main__":
    download()
    w = pd.read_csv(DIR / "ima_semanal.csv", index_col=0, parse_dates=True)
    print(w.head(3).to_string()); print(w.tail(2).to_string()); print(len(w), "weeks")
    for k, c in SGS.items():
        a = sgs(c)
        j = pd.concat([a, w[k]], axis=1, keys=["bcb", "anbima"]).dropna()
        print(k, "common dates:", len(j), "max difference:", float((j.bcb / j.anbima - 1).abs().max()) if len(j) else None)
