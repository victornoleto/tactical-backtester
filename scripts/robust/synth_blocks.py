"""Synthetic markets with long blocks (mean of 120 days) so as not to break trends.

    python -m scripts.robust.synth_blocks                                   # shortlist, output/robust/
    python -m scripts.robust.synth_blocks fdn_xlu yypt --out output/portfolio/leveraged_3x

Strategy and buy & hold are annualized over the same year basis (see tbt.robust.synthetic_test).
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from tbt import robust as rb
from scripts.robust.robustness import OUT, SHORTLIST, prepare


def one(key, block=120, n=150, out=None):
    p = prepare(key)
    df = rb.synthetic_test(p.spec, p.O, p.C, years=10, n_paths=n, mean_block=block, seed=11)
    df.to_csv(Path(out or OUT) / f"{key}_synth{block}.csv", index=False)
    return key, rb.summarize_synth(df)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("keys", nargs="*", default=SHORTLIST)
    ap.add_argument("--block", type=int, default=120)
    ap.add_argument("--paths", type=int, default=150)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    k = len(a.keys)
    rows = {}
    with ProcessPoolExecutor(min(a.jobs, k)) as ex:
        for key, s in ex.map(one, a.keys, [a.block] * k, [a.paths] * k, [a.out] * k):
            rows[key] = s["strategy"]
            rows[key]["B&H: CAGR median"] = s["B&H"]["CAGR median"]
            rows[key]["B&H: CAGR after tax (liq.) median"] = s["B&H"]["CAGR after tax (liq.) median"]
            rows[key]["B&H: Max DD median"] = s["B&H"]["Max DD median"]
            print(key, {kk: round(float(v), 3) for kk, v in rows[key].items()}, flush=True)
    pd.DataFrame(rows).T.to_csv(Path(a.out) / f"summary_synth{a.block}.csv")


if __name__ == "__main__":
    main()
