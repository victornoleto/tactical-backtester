"""Tax scenarios for the Brazilian investor: how much each simplification of the study weighs.

    python -m scripts.robust.brazil_tax_scenarios [keys of scripts.robust.robustness.SPECS]

A. study rule: adjusted prices (dividend becomes capital gain), tax computed in USD, without
   carrying over losses from previous years;
B. A + loss carry-over (text of Law 14,754/2023);
C. A + tax computed in reais with the PTAX of the purchase and the sale (as the law requires);
D. cash dividends with 30% withheld at source in the US (no credit in Brazil), tax in USD;
E. C + D: tax in reais and dividends with withholding, without loss carry-over;
F. E + loss carry-over.
All with close→open execution, 5 bps, liquidated at the end. Output: output/robust/brazil_tax_scenarios.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from tbt.ohlc import load_panels, load_ptax, real_panels
from tbt.sim import simulate
from scripts.robust.robustness import SPECS, prepare

DEFAULT = ["blend", "simple_sp500", "fdn_xlu", "blend3x_a", "blend3x_c"]


def scenarios(key: str) -> list[dict]:
    p = prepare(key)
    tk = sorted(c for c in p.W.columns if (p.W[c] != 0).any())
    Cr, Or, Dv, _ = real_panels(tk, p.C.index)
    fx = load_ptax().reindex(p.C.index).ffill().bfill()
    kw = dict(start=p.start, exec="next_open")
    adj, raw = (p.W, p.O, p.C), (p.W, Or, Cr)
    sc = {"A. study rule (USD, no carry-over)": simulate(*adj, **kw),
          "B. A + loss carry-over": simulate(*adj, carry_loss=True, **kw),
          "C. A + tax computed in reais (PTAX)": simulate(*adj, fx=fx, **kw),
          "D. dividends with 30% withheld at source": simulate(*raw, div=Dv, div_tax=0.30, **kw),
          "E. C + D": simulate(*raw, div=Dv, div_tax=0.30, fx=fx, **kw),
          "F. E + loss carry-over": simulate(*raw, div=Dv, div_tax=0.30, fx=fx, carry_loss=True, **kw)}
    base = sc["A. study rule (USD, no carry-over)"].stats("net")["cagr_liq"]
    Wq = pd.DataFrame({"QQQ": 1.0}, index=p.C.index)
    Cf, Of, _ = load_panels(["QQQ"])
    Cq, Oq, Dq, _ = real_panels(["QQQ"], p.C.index)
    bq = {"A. study rule (USD, no carry-over)": simulate(Wq, p.O, p.C, start=p.start, exec="close", cost_bps=0),
          "C. A + tax computed in reais (PTAX)": simulate(Wq, p.O, p.C, start=p.start, exec="close", cost_bps=0, fx=fx),
          "E. C + D": simulate(Wq, Oq, Cq, start=p.start, exec="close", cost_bps=0, div=Dq, div_tax=0.30, fx=fx)}
    rows = []
    for lab, s in sc.items():
        n = s.stats("net")
        rows.append({"key": key, "strategy": p.name, "scenario": lab, "CAGR after tax (liq.)": n["cagr_liq"],
                     "difference p.p.": (n["cagr_liq"] - base) * 100, "Max DD after tax": n["max_dd"],
                     "QQQ in the same scenario": bq[lab].stats("net")["cagr_liq"] if lab in bq else float("nan")})
    return rows


def main(argv=None):
    keys = (argv if argv is not None else sys.argv[1:]) or DEFAULT
    df = pd.DataFrame([r for k in keys for r in scenarios(k)])
    Path("output/robust").mkdir(parents=True, exist_ok=True)
    df.to_csv("output/robust/brazil_tax_scenarios.csv", index=False)
    show = df.copy()
    for c in ("CAGR after tax (liq.)", "Max DD after tax", "QQQ in the same scenario"):
        show[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:.1%}")
    show["difference p.p."] = df["difference p.p."].map("{:+.2f}".format)
    print(show.drop(columns=["key"]).to_string(index=False))
    assert all(k in SPECS for k in keys)


if __name__ == "__main__":
    main()
