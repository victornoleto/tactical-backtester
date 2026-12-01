"""tbt/robust.py, synthetic markets: strategy years × benchmark years (H1) and the 0.94 factor (H8).

    python -m audit.robust.check_robust_synth

Part 1 demonstrates the problem with a "strategy" that is QQQ's own buy & hold.
Part 2 recomputes the tables of section 7 of the REPORT from the CSVs already saved in output/robust/
(no need to rerun the Monte Carlo: the fix is a change of exponent).
"""
from audit.infra._common import h, np, panels, pd, report

from tbt import robust as rb
from scripts.robust.robustness import SPECS, Spec

TAX = 0.15
YEARS, WARM = 10, 300
L = YEARS * 252 + WARM
IDX = pd.bdate_range("2000-01-03", periods=L)
Y_CAL = (IDX[-1] - IDX[WARM]).days / 365.25      # years that tbt.metrics.stats uses for the strategy
Y_TD = (L - WARM - 1) / 252                       # years in trading days (252 convention)


def liq_cagr(c, years):
    """CAGR of a buy & hold taxed only at liquidation (15% on the gain)."""
    tot = (1 + c) ** years
    return (tot - TAX * np.maximum(tot - 1, 0)) ** (1 / years) - 1


def tables(df: pd.DataFrame) -> tuple[dict, dict]:
    old = {"CAGR median": df.cagr.median(), "CAGR after tax (liq.) median": df.cagr_after_tax.median(),
           "B&H CAGR median": df.bench_cagr.median(),
           "P(CAGR > B&H)": (df.cagr > df.bench_cagr).mean(),
           "P(after tax > B&H after tax)": (df.cagr_after_tax > df.bench_cagr * 0.94).mean(),
           "P(DD smaller)": (df.max_dd > df.bench_dd).mean()}
    # fix: same year basis for both sides (252 trading-day convention)
    s_tot, s_tot_net = (1 + df.cagr) ** Y_CAL, (1 + df.cagr_after_tax) ** Y_CAL
    b_tot = (1 + df.bench_cagr) ** YEARS
    s, s_net, b = s_tot ** (1 / Y_TD) - 1, s_tot_net ** (1 / Y_TD) - 1, b_tot ** (1 / Y_TD) - 1
    b_net = liq_cagr(b, Y_TD)
    new = {"CAGR median": s.median(), "CAGR after tax (liq.) median": s_net.median(), "B&H CAGR median": b.median(),
           "B&H after tax (liq.) median": b_net.median(),
           "P(CAGR > B&H)": (s_tot > b_tot).mean(), "P(after tax > B&H after tax)": (s_net > b_net).mean(),
           "P(DD smaller)": (df.max_dd > df.bench_dd).mean()}
    return old, new


with report("check_robust_synth"):
    h("0. Year basis")
    print(f"synthetic path: {L} sessions in bdate_range; evaluation from IDX[{WARM}] to IDX[-1] = {L - WARM - 1} returns")
    print(f"years used for the STRATEGY (tbt/metrics.py:37, calendar days/365.25): {Y_CAL:.4f}")
    print(f"years used for the B&H (tbt/robust.py:118, `years`):                      {YEARS}")
    print(f"=> with the same total return, the strategy shows a higher CAGR: 15% becomes "
          f"{(1.15 ** (YEARS / Y_CAL) - 1):.2%}, 20% becomes {(1.20 ** (YEARS / Y_CAL) - 1):.2%}")

    h("1. Demonstration: 'strategy' = 100% QQQ (should TIE with B&H QQQ, minus cost and 1 day)")
    C, O = panels(["QQQ", "SPY", "SHY"])
    df = rb.synthetic_test(lambda c: pd.DataFrame({"QQQ": 1.0}, index=c.index), O, C, n_paths=60, seed=3)
    print(df[["cagr", "bench_cagr"]].describe().loc[["mean", "50%"]].round(4).to_string())
    print(f"P(strategy > B&H) reported by the code: {(df.cagr > df.bench_cagr).mean():.0%}  "
          f"(expected ~0%: it is the same asset, with 5 bps of cost and entry 1 day later)")
    tot_s, tot_b = (1 + df.cagr) ** Y_CAL, (1 + df.bench_cagr) ** YEARS
    print(f"total return ratio strategy / B&H: median {np.median(tot_s / tot_b):.4f} "
          f"(~1: the CAGR difference is just the exponent)")
    print(f"with the same year basis: P(strategy > B&H) = {(tot_s > tot_b).mean():.0%}")
    print(f"mean bias of the strategy's CAGR: {((1 + df.cagr) - (tot_s ** (1 / YEARS))).mean() * 100:.2f} p.p./year")
    print("\n0.94 factor (tbt/robust.py:133) × B&H actually taxed at liquidation:")
    for g in (0.05, 0.10, 0.15, 0.20, 0.30):
        print(f"  B&H {g:.0%}: ×0.94 = {g * 0.94:.2%} · liquidated at 15% = {liq_cagr(g, 10):.2%}")

    h("2. Section 7 tables of the REPORT recomputed (before × after), 20-day blocks")
    rows_o, rows_n = {}, {}
    for key, sp in SPECS.items():
        o, n = tables(pd.read_csv(f"output/robust/{key}_synth.csv"))
        rows_o[sp["name"][:24]], rows_n[sp["name"][:24]] = o, n
    fmt = lambda d: pd.DataFrame(d).T.map(lambda v: f"{v:.1%}")  # noqa: E731
    print("BEFORE (as in the REPORT; column 'Synthetic P(> B&H)'):")
    print(fmt(rows_o).to_string())
    print("\nAFTER (same year basis; B&H taxed at liquidation):")
    print(fmt(rows_n).to_string())

    h("3. Same, 120-day blocks (table 'synthetic markets with long blocks')")
    rows_o, rows_n = {}, {}
    for key, sp in SPECS.items():
        o, n = tables(pd.read_csv(f"output/robust/{key}_synth120.csv"))
        rows_o[sp["name"][:24]], rows_n[sp["name"][:24]] = o, n
    print("BEFORE:")
    print(fmt(rows_o).to_string())
    print("\nAFTER:")
    print(fmt(rows_n).to_string())
    pd.concat({"before": pd.DataFrame(rows_o).T, "after": pd.DataFrame(rows_n).T}, axis=1).to_csv(
        "audit/out/synth120_before_after.csv")
