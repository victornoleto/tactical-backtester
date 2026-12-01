"""Downloads OHLC (Alpaca + yfinance) for a list of tickers in batches, tolerating failures.

    uv run python -m scripts.data.fetch_ohlc symphonies          # every ticker used by data/composer/*_symphony.json
    uv run python -m scripts.data.fetch_ohlc tickers.json        # a JSON list of tickers
"""
import json
import sys
from pathlib import Path

from tbt.composer import Symphony
from tbt.ohlc import CACHE, fetch_alpaca, fetch_yf, has_alpaca, splice


def symphony_tickers() -> list[str]:
    need = set()
    for f in Path("data/composer").glob("*_symphony.json"):
        try:
            need |= {t for t in Symphony.load(f).tickers() if isinstance(t, str)}
        except Exception:  # noqa: BLE001  (trees with unsupported nodes are skipped, as in composer_screen)
            pass
    return sorted(need)


todo = symphony_tickers() if sys.argv[1] == "symphonies" else json.load(open(sys.argv[1]))
CACHE.mkdir(parents=True, exist_ok=True)
fails = []
for i in range(0, len(todo), 50):
    batch = [t for t in todo[i:i + 50] if not (CACHE / f"{t}.csv").exists()]
    alp = {}
    if has_alpaca() and batch:
        try:
            alp = fetch_alpaca(batch)
        except Exception as e:  # noqa: BLE001
            print("alpaca failed on batch", i, e)
    for t in batch:
        try:
            try:
                yfd = fetch_yf(t)
            except Exception:  # noqa: BLE001
                yfd = None
            if yfd is None and t not in alp:
                raise ValueError("no data")
            df = splice(yfd, alp.get(t)) if yfd is not None else alp[t]
            df.to_csv(CACHE / f"{t}.csv")
        except Exception as e:  # noqa: BLE001
            fails.append((t, str(e)[:60]))
    print(f"{min(i + 50, len(todo))}/{len(todo)} · failures {len(fails)}", flush=True)
json.dump(fails, open("data/ohlc_fails.json", "w"))
print("done", len(fails))
