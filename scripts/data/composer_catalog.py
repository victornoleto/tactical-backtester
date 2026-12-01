"""Composer's public symphony catalog, the screening candidates, and every symphony's tree.

    uv run python -m scripts.data.composer_catalog catalog      # data/composer/catalog.json (~2,700 records)
    uv run python -m scripts.data.composer_catalog candidates   # data/composer/candidates.json (from the catalog)
    uv run python -m scripts.data.composer_catalog trees        # data/composer/<id>_symphony.json for the catalog

`catalog` reads Composer's public Algolia index (`production_symphony`) with the short-lived search key that
Composer's web app gets from its public endpoint; no login. `candidates` applies the screening rule of section 5.2
of the full study: tier 1 = only tickers of the core universe (`CORE` in `scripts/composer/composer_screen.py`) and at most
150 nodes; tier 2 = core plus the extended universe below and at most 60 nodes; both with at least 250 trading
days after the author's last edit (`stats.size` of the catalog record). `trees` downloads each symphony through
the public backtest API (`tbt.composer.fetch_score`); official backtests are fetched on demand by the scripts
that need them.
"""
from __future__ import annotations

import http.client
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data" / "composer"
KEYS = "https://stagehand-api.composer.trade/api/v1/public/algolia/search-keys"
APP = "FG1WUSWT4V"
HEADERS = {"User-Agent": "Mozilla/5.0"}
CORE = set("SPY QQQ VOO IVV SSO UPRO SPXL QLD TQQQ SH SDS SPXU SPXS PSQ QID SQQQ TLT IEF SHY BIL SHV BSV "
           "TMF TMV TBT UBT TBF TYO GLD IAU UGL UUP USDU BND AGG".split())
EXTENDED = set("BTAL DBC DIA IWM PDBC SMH SOXL SOXS SOXX SPLV SVXY TECL TECS UDOW UVXY VIXM VIXY VXX XLK XLP XLU "
               "XLV".split())


def _json(url: str, body: dict | None = None, headers: dict | None = None, tries: int = 4):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={**HEADERS, **(headers or {})})
    for i in range(tries):
        try:
            return json.load(urllib.request.urlopen(req, timeout=120))
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def cmd_catalog() -> None:
    idx = next(i for i in _json(KEYS)["indexes"] if i["index_id"] == "symphony")
    hdr = {"X-Algolia-Application-Id": APP, "X-Algolia-API-Key": idx["api_key"], "Content-Type": "application/json"}
    url = f"https://{APP}-dsn.algolia.net/1/indexes/{idx['index_name']}/query"
    hits, page, pages = [], 0, 1
    while page < pages:
        r = _json(url, {"params": urllib.parse.urlencode({"query": "", "hitsPerPage": 500, "page": page, "attributesToRetrieve": "*"})}, hdr)
        hits += [{k: v for k, v in h.items() if not k.startswith("_")} for h in r["hits"]]
        pages, page = r["nbPages"], page + 1
    if len(hits) < r["nbHits"]:
        raise RuntimeError(f"got {len(hits)} of {r['nbHits']} hits: Algolia's pagination limit was reached")
    D.mkdir(parents=True, exist_ok=True)
    (D / "catalog.json").write_text(json.dumps(hits), encoding="utf-8")
    print(f"catalog.json: {len(hits)} symphonies")


def candidates(catalog: list[dict]) -> list[list]:
    out = []
    for h in catalog:
        tickers = {t["ticker"] for t in h.get("tickers") or []}
        nodes, days = h.get("node_count") or 0, (h.get("stats") or {}).get("size") or 0
        if not tickers or days < 250:
            continue
        if tickers <= CORE and nodes <= 150:
            out.append([h["symphony_id"], 1])
        elif tickers <= CORE | EXTENDED and nodes <= 60:
            out.append([h["symphony_id"], 2])
    return out


def cmd_candidates() -> None:
    c = candidates(json.load(open(D / "catalog.json", encoding="utf-8")))
    (D / "candidates.json").write_text(json.dumps(c))
    print(f"candidates.json: {len(c)} ({sum(t == 1 for _, t in c)} tier 1, {sum(t == 2 for _, t in c)} tier 2)")


def cmd_trees() -> None:
    from tbt.composer import fetch_score
    ids = [h["symphony_id"] for h in json.load(open(D / "catalog.json", encoding="utf-8"))]
    fails = 0
    for i, sid in enumerate(ids, 1):
        try:
            fetch_score(sid)
        except Exception as e:  # noqa: BLE001  (a few public IDs are not served by the API)
            fails += 1
            print(f"{sid}: {type(e).__name__}: {str(e)[:80]}")
        if i % 200 == 0:
            print(f"{i}/{len(ids)}")
    print(f"trees: {len(ids) - fails} of {len(ids)}")


if __name__ == "__main__":
    {"catalog": cmd_catalog, "candidates": cmd_candidates, "trees": cmd_trees}[sys.argv[1]]()
