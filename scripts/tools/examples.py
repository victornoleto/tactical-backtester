"""Examples of using the API in Python: all the default strategies + ad hoc strategies.

    python -m scripts.tools.examples
"""
from tbt import ind, load_prices
from tbt.engine import run
from tbt.report import compare, fmt_table, save_report
from tbt.strategy import (STRATEGIES, Blend, BuyHold, Custom, LeverageLadder, Rules, SMARegime,
                         leverage_to_weights)

px = load_prices()
q = px["QQQ"]

# 1) Ad hoc rules without creating a class: RSI(2) < 10 above the SMA200 -> QLD; exits with RSI(2) > 70.
rsi2_qld = Rules(
    entry=lambda p: (ind.rsi(p.QQQ, 2) < 10) & (p.QQQ > ind.sma(p.QQQ, 200)),
    exit=lambda p: (ind.rsi(p.QQQ, 2) > 70) | (p.QQQ < ind.sma(p.QQQ, 200)),
    risk_on="QLD", label="Rules RSI2→QLD",
)


# 2) Custom: returns the 0..3 leverage directly.
def trend_and_vol(p):
    s = p.QQQ
    lev = 1.0 * (s > ind.sma(s, 200)) + 1.0 * (ind.ema(s, 20) > ind.ema(s, 100)) \
        + 1.0 * (ind.realized_vol(s, 20) < 0.20)
    return lev * (s > ind.sma(s, 200))  # outside the trend = cash


custom = Custom(fn=trend_and_vol, label="Custom trend+vol")

# 3) Blend: ensemble of several SMA lengths (reduces dependence on a single parameter).
ens = Blend(strategies=[SMARegime(n=n, risk_on="TQQQ") for n in (100, 150, 200, 250)],
            label="Blend SMA100-250 TQQQ")

strats = [cls() for key, cls in STRATEGIES.items() if key != "buy_hold"] + [rsi2_qld, custom, ens]
bench = [BuyHold(asset=a) for a in ("QQQ", "QLD", "TQQQ")]

for label, start, end in (("Full period", None, None), ("In-sample ≤2010", None, "2010-12-31"),
                          ("Out-of-sample 2011+", "2011-01-01", None)):
    res = [run(s, px, start=start, end=end) for s in strats] + \
          [run(b, px, start=start, end=end, cost_bps=0) for b in bench]
    print(f"\n=== {label} ===")
    print(fmt_table(compare(res), ["cagr", "vol", "sharpe", "max_dd", "calmar", "time_in_market",
                                   "avg_exposure", "trades_yr"]).to_string())

best = [run(s, px) for s in (LeverageLadder(), ens)] + [run(b, px, cost_bps=0) for b in bench]
print("\nReport:", save_report(best, "output/tools/examples.html", title="Examples").resolve())
