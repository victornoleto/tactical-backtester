"""tbt/sim.py: tax on the 1st trading day of the year, pro-rata sale, liquidation_after_tax, theoretical tax, and what the
"after tax" curve leaves out (tax of the current year + unrealized gain).

    python -m audit.sim.check_sim_tax
"""
from audit.infra._common import h, np, panels, pd, report

from tbt.sim import simulate
from scripts.robust.robustness import SPECS, Spec

with report("check_sim_tax"):
    h("1. Tax paid on the 1st trading day of the following year, with a pro-rata sale when there is no cash (hand calculation)")
    dates = pd.to_datetime(["2020-12-28", "2020-12-29", "2020-12-30", "2021-01-04", "2021-01-05", "2021-01-06"])
    c = pd.DataFrame({"A": [100, 150, 150, 150, 150, 150]}, index=dates, dtype=float)
    w = pd.DataFrame({"A": [1, 0.5, 1, 1, 1, 1]}, index=dates, dtype=float)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0.15)
    print(r.net.ledger.to_string(index=False))
    print(r.net.taxes.to_string(index=False))
    print("equity after tax:", r.net.equity.tolist(), "· liquidation:", r.net.liquidation_after_tax)
    # 100 shares at 100; sells 50 at 150 (+2500 in 2020); rebuys 50 at 150 -> average cost 125.
    # 01/04/2021: tax 375, no cash -> sells 2.5 shares (gain 62.5 goes into 2021). Equity 15000-375 = 14625.
    # Liquidation: unrealized 97.5 × 25 = 2437.5; +62.5 = 2500 -> tax 375 -> 14250.
    assert abs(r.net.taxes.set_index("year").loc[2020, "tax"] - 375) < 1e-9
    assert abs(r.net.equity.iloc[-1] - 14625) < 1e-9
    assert abs(r.net.liquidation_after_tax - 14250) < 1e-9
    assert abs(r.net.ledger.iloc[-1]["pnl"] - 62.5) < 1e-9
    print("OK: matches the hand calculation (tax 375; pro-rata sale of 2.5 shares; liquidation 14,250).")

    h("2. next_open at the year turn: the tax goes out at the OPEN of the 1st trading day, before the pending order")
    d2 = pd.to_datetime(["2020-12-28", "2020-12-29", "2020-12-30", "2020-12-31", "2021-01-04", "2021-01-05"])
    c2 = pd.DataFrame({"A": [100, 100, 150, 150, 150, 150]}, index=d2, dtype=float)
    o2 = pd.DataFrame({"A": [100, 100, 150, 150, 120, 150]}, index=d2, dtype=float)
    w2 = pd.DataFrame({"A": [1, 1, 0.5, 1, 1, 1]}, index=d2, dtype=float)
    r = simulate(w2, o2, c2, exec="next_open", cost_bps=0, tax_rate=0.15)
    print(r.net.ledger.to_string(index=False))
    print(r.net.taxes.to_string(index=False))
    # buys 100 at O=100; sells 50 at O=150 on 12/31 (+2500); on 01/04: pays tax 375 from cash (7500) and only
    # then executes the pending rebuy with 7125 at O=120 -> 59.375 shares.
    assert abs(r.net.ledger.iloc[-1]["qty"] - 7125 / 120) < 1e-9
    print("=> OK: on 01/04 the tax (375) comes out of cash BEFORE the pending order, which buys 7125/120 = 59.375 shares.")

    h("3. 'Theoretical' tax of the pre-tax version × tax actually paid in the after-tax version")
    spec = Spec(SPECS["qqq_2007"]["ids"])
    C, O = panels(spec.tickers())
    s = simulate(spec(C), O, C, start=C.index[260], exec="next_open")
    t = s.gross.taxes.merge(s.net.taxes, on="year", suffixes=("_theoretical", "_paid"))
    t["diff_%"] = (t["tax_paid"] / t["tax_theoretical"].replace(0, np.nan) - 1) * 100
    print(t.round(1).to_string(index=False))
    print(f"theoretical sum {t.tax_theoretical.sum():,.0f} · paid sum {t.tax_paid.sum():,.0f}")
    print("=> the 'theoretical' one is computed on the PRE-TAX book, whose equity is larger (it paid no tax):")
    print("   it overestimates the tax in dollars and grows over time. It is informational only; no REPORT number uses it.")

    h("4. What the 'after tax' curve does NOT deduct: current-year tax and unrealized gain")
    rows = []
    for key, sp in SPECS.items():
        spec = Spec(sp["ids"])
        C, O = panels(spec.tickers() | {"QQQ", "SPY"})
        s = simulate(spec(C), O, C, start=C.index[260], exec="next_open")
        n = s.stats("net")
        tx = s.net.taxes
        pend = float(tx.loc[tx.get("pending").fillna(False).astype(bool), "tax"].sum()) if "pending" in tx else 0.0
        eq = s.net.equity.iloc[-1]
        rows.append({"strategy": sp["name"][:28], "CAGR after tax (curve)": n["cagr"], "CAGR after tax liquidated": n["cagr_liq"],
                     "diff p.p.": (n["cagr"] - n["cagr_liq"]) * 100, "last year's pending tax / equity": pend / eq,
                     "(equity - liquidation) / equity": 1 - s.net.liquidation_after_tax / eq})
    # buy & hold QQQ in the same simulator
    C, O = panels(["QQQ"])
    for st in ("2008-04-10", "2012-01-03"):
        b = simulate(pd.DataFrame({"QQQ": 1.0}, index=C.index), O, C, start=st, exec="close", cost_bps=0)
        n = b.stats("net")
        rows.append({"strategy": f"B&H QQQ since {st[:4]}", "CAGR after tax (curve)": n["cagr"],
                     "CAGR after tax liquidated": n["cagr_liq"], "diff p.p.": (n["cagr"] - n["cagr_liq"]) * 100,
                     "last year's pending tax / equity": 0.0,
                     "(equity - liquidation) / equity": 1 - b.net.liquidation_after_tax / b.net.equity.iloc[-1]})
    df = pd.DataFrame(rows).set_index("strategy")
    show = df.copy().astype(object)
    for col in df:
        show[col] = df[col].map((lambda v: f"{v:.2f}") if col == "diff p.p." else (lambda v: f"{v:.2%}"))
    print(show.to_string())
    print("=> in the REPORT tables, the strategy appears with the curve's 'CAGR after tax' and the B&H with 'liquidated'.")
    print("   The 'diff p.p.' column is how much the strategy is favored in that comparison.")
