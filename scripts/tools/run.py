"""Runs a strategy against the benchmarks and generates an HTML report.

Examples:
    python -m scripts.tools.run --strategy sma_regime --param n=200 --param enter_band=0.04 --param exit_band=0.03
    python -m scripts.tools.run --strategy rsi_dip --param risk_on=QLD --start 2000-01-01
    python -m scripts.tools.run --list
"""
from __future__ import annotations

import argparse
import ast
import inspect

from tbt import load_prices
from tbt.engine import run
from tbt.optimize import sensitivity
from tbt.report import compare, fmt_table, save_report
from tbt.strategy import STRATEGIES, BuyHold


def parse_value(v: str):
    try:
        return ast.literal_eval(v)
    except (ValueError, SyntaxError):
        return v  # string (e.g. TQQQ, sma)


def parse_params(items) -> dict:
    out = {}
    for it in items or []:
        k, v = it.split("=", 1)
        out[k.strip()] = parse_value(v.strip())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--strategy", "-s", default="sma_regime")
    ap.add_argument("--param", "-p", action="append", help="k=v (repeatable)")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--cost", type=float, default=5.0, help="cost in bps per turnover (default 5)")
    ap.add_argument("--cash-rate", type=float, default=0.0, help="annual yield on cash, e.g. 0.03")
    ap.add_argument("--delay", type=int, default=1, help="1 = executes at the signal's close")
    ap.add_argument("--benchmarks", default="QQQ,QLD,TQQQ")
    ap.add_argument("--out", default=None, help="HTML path (default output/tools/<strategy>.html)")
    ap.add_argument("--sens", action="store_true", help="includes a cost × delay sensitivity table")
    ap.add_argument("--list", action="store_true", help="lists strategies and parameters")
    a = ap.parse_args(argv)

    if a.list:
        for key, cls in STRATEGIES.items():
            doc = (inspect.getdoc(cls) or "").splitlines()[0] if inspect.getdoc(cls) else ""
            print(f"{key:12s} {cls.__name__}: {doc}\n{'':12s} {cls.defaults}\n")
        return

    prices = load_prices()
    strat = STRATEGIES[a.strategy](**parse_params(a.param))
    kw = dict(start=a.start, end=a.end, cost_bps=a.cost, cash_rate=a.cash_rate, delay=a.delay)
    res = [run(strat, prices, **kw)]
    for b in filter(None, a.benchmarks.split(",")):
        res.append(run(BuyHold(asset=b.strip()), prices, **{**kw, "cost_bps": 0}))

    print(fmt_table(compare(res)).to_string())
    extra = ""
    if a.sens:
        sens = sensitivity(strat, prices, start=a.start, end=a.end)
        print("\nSensitivity:\n", sens.round(3).to_string(index=False))
        extra = "<h2>Sensitivity (cost × delay)</h2>" + sens.round(3).to_html(classes="t", border=0, index=False)
    out = a.out or f"output/tools/{a.strategy}.html"
    print("\nReport:", save_report(res, out, title=strat.name, extra_html=extra).resolve())


if __name__ == "__main__":
    main()
