"""Sharpe with a risk-free rate, cash at 0%, realistic costs and a fair comparison with buy & hold.

    python -m audit.method.rf_costs
"""
import json
import warnings

from audit.infra._common import COMPOSER, OUT, h, np, panels, pd, report, universe_returns

from tbt.composer import Symphony
from tbt.sim import simulate
from audit.infra.sim2 import simulate2
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")
# 3-month T-bill, approximate annual average, for dates before BIL (05/30/2007)
PRE_BIL = {2002: 0.016, 2003: 0.010, 2004: 0.014, 2005: 0.032, 2006: 0.047, 2007: 0.047}


def rf_series(index) -> pd.Series:
    bil = pd.read_csv("data/ohlc/BIL.csv", index_col="date", parse_dates=True)["close"].pct_change()
    rf = bil.reindex(index)
    pre = pd.Series([(1 + PRE_BIL.get(d.year, 0.03)) ** (1 / 252) - 1 for d in index], index=index)
    return rf.where(rf.notna(), pre)


def shp(r, rf=None):
    x = r.dropna() if rf is None else (r - rf.reindex(r.index)).dropna()
    return x.mean() / x.std() * np.sqrt(252)


if __name__ == "__main__":
    with report("rf_costs"):
        h("1. Sharpe with rf = 0 (REPORT) × Sharpe in excess of the T-bill (BIL)")
        rows, keep = [], {}
        for key, sp in list(SPECS.items()) + [("QQQ", None), ("SPY", None), ("SHY", None)]:
            if sp is None:
                C, O = panels([key])
                W, name = pd.DataFrame({key: 1.0}, index=C.index), f"B&H {key}"
                kw = dict(exec="close", cost_bps=0)
                start = pd.Timestamp("2008-06-10")
            else:
                spec = Spec(sp["ids"])
                C, O = panels(spec.tickers())
                W, name, kw, start = spec(C), sp["name"][:26], dict(exec="next_open"), C.index[260]
            s = simulate(W, O, C, start=start, **kw)
            rf = rf_series(s.gross.equity.index)
            rg, rn = s.gross.equity.pct_change().iloc[1:], s.net.equity.pct_change().iloc[1:]
            w = s.gross.weights
            safe = w[[c for c in w.columns if c in ("BIL", "SHV", "SHY", "BSV", "CASH")]].sum(axis=1).mean()
            r12 = rg.loc["2012-01-03":]
            rows.append({"strategy": name, "since": start.date(), "% of time in BIL/SHY/cash": safe,
                         "gross Sharpe rf=0": shp(rg), "gross Sharpe − rf": shp(rg, rf), "drawdown": shp(rg) - shp(rg, rf),
                         "Sharpe after tax rf=0": shp(rn), "Sharpe after tax − rf": shp(rn, rf),
                         "2012+: rf=0": shp(r12), "2012+: − rf": shp(r12, rf)})
            keep[name] = rg
        df = pd.DataFrame(rows).set_index("strategy")
        show = df.copy().astype(object)
        for c in df.columns[2:]:
            show[c] = df[c].map("{:.2f}".format)
        show["% of time in BIL/SHY/cash"] = df["% of time in BIL/SHY/cash"].map("{:.0%}".format)
        print(show.to_string())
        print(f"mean rf over the 2008-06 → 2026-11 period: {rf_series(keep['B&H QQQ'].index).mean() * 252:.2%} p.a.; "
              f"2022-2026: {rf_series(keep['B&H QQQ'].loc['2022-01-01':].index).mean() * 252:.2%} p.a.")
        print("=> rf>0 lowers EVERYONE's Sharpe (including QQQ's). What matters is the difference versus QQQ:")
        q0, q1 = df.loc["B&H QQQ", "gross Sharpe rf=0"], df.loc["B&H QQQ", "gross Sharpe − rf"]
        d = pd.DataFrame({"edge over QQQ, rf=0": df["gross Sharpe rf=0"] - q0, "edge over QQQ, − rf": df["gross Sharpe − rf"] - q1})
        print(d.round(2).to_string())

        h("2. Universe: 'beats QQQ on Sharpe in the OOS' with rf (gross × gross)")
        R = universe_returns()
        smp = pd.read_csv(OUT / "oos_fix_sample.csv")
        q = pd.read_csv("data/ohlc/QQQ.csv", index_col="date", parse_dates=True)["close"].pct_change().reindex(R.index)
        rf = rf_series(R.index)
        a = b = n = 0
        for sid, oos in zip(smp["id"], pd.to_datetime(smp["oos_start"])):
            r = R[sid].loc[oos:].dropna()
            if len(r) < 60:
                continue
            qq = q.reindex(r.index)
            a += shp(r) > shp(qq)
            b += shp(r, rf) > shp(qq, rf)
            n += 1
        print(f"n={n} · rf=0: {a / n:.1%} · in excess of the T-bill: {b / n:.1%}")

        h("3. Cash at 0%: how much weight is left unallocated? (sample of 300 universe symphonies + shortlist)")
        full = pd.read_csv("output/composer/composer_full_ok.csv")
        un = []
        for sid in full.sample(300, random_state=3)["id"]:
            sym = Symphony(json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8")))
            C, _ = panels(sym.tickers())
            W = sym.weights(C).loc[max(C.index[260], pd.Timestamp("2012-01-03")):]
            un.append(float((1 - W.sum(axis=1)).clip(lower=0).mean()))
        un = pd.Series(un)
        print(f"mean unallocated weight (becomes cash at 0%): median {un.median():.2%} · mean {un.mean():.2%} · "
              f"symphonies with > 5% unallocated: {(un > 0.05).mean():.1%} · > 20%: {(un > 0.20).mean():.1%}")
        for key in ("blend", "simple_sp500"):
            spec = Spec(SPECS[key]["ids"])
            C, O = panels(spec.tickers())
            W = spec(C)
            rf = rf_series(C.index)
            a_ = simulate2(W, O, C, start=C.index[260], exec="next_open")
            b_ = simulate2(W, O, C, start=C.index[260], exec="next_open", cash_ret=rf)
            print(f"{SPECS[key]['name'][:20]}: CAGR after tax with cash at 0% {a_.stats('net')['cagr']:.2%} · cash earning T-bill "
                  f"{b_.stats('net')['cagr']:.2%} (mean weight in cash {a_.net.weights['CASH'].mean():.2%})")

        h("4. Costs: fixed 5 bps × scenarios by ETF type and IBKR minimum commission")
        # estimated half-spread + slippage (bps per side); the open is more expensive than the closing auction
        tiers = {"liquid (SPY QQQ)": (["SPY", "QQQ", "QQQM", "SPYM"], 1.0), "leveraged/inverse": (["QLD", "TQQQ", "SSO", "PSQ", "QID", "USD", "SMH"], 3.0),
                 "fixed income": (["SHY", "BIL", "SHV", "BSV", "BND", "IEF", "TLT", "GLD"], 1.5)}
        def cost_map(mult=1.0, extra=0.0):
            m = {"*": 5.0}
            for _, (tk, c) in tiers.items():
                for t in tk:
                    m[t] = c * mult + extra
            return m
        rows = []
        for key in ("blend", "simple_sp500", "beat_v2", "qld_ftlt", "pop_bot", "qqq_2007"):
            spec = Spec(SPECS[key]["ids"])
            C, O = panels(spec.tickers())
            W = spec(C)
            st = C.index[260]
            r = {"strategy": SPECS[key]["name"][:24]}
            base = simulate2(W, O, C, start=st, exec="next_open", cost_bps=5.0)
            yrs = (C.index[-1] - st).days / 365.25
            r["orders/year"] = len(base.gross.ledger) / yrs
            r["turnover/year (× equity)"] = float((base.gross.ledger.groupby("date")["value"].sum() / base.gross.equity).sum() / yrs)
            for lab, cb in (("0 bps", 0.0), ("5 bps (REPORT)", 5.0), ("per ETF (1/3/1.5)", cost_map()),
                            ("per ETF + 3 bps at the open", cost_map(extra=3.0)), ("per ETF ×3 (stress)", cost_map(mult=3.0)),
                            ("20 bps", 20.0)):
                r[lab] = simulate2(W, O, C, start=st, exec="next_open", cost_bps=cb).stats("net")["cagr"]
            rows.append(r)
        c = pd.DataFrame(rows).set_index("strategy")
        show = c.copy().astype(object)
        for col in c.columns[2:]:
            show[col] = c[col].map("{:.1%}".format)
        show["orders/year"] = c["orders/year"].map("{:.0f}".format)
        show["turnover/year (× equity)"] = c["turnover/year (× equity)"].map("{:.1f}".format)
        print("CAGR after tax, execution close→open:")
        print(show.to_string())
        print("\nMinimum commission per order (IBKR Pro: US$ 1.00 on the fixed plan; US$ 0.35 on the tiered), in % of capital per year:")
        mc = pd.DataFrame({f"US$ {cap:,}".replace(",", "."): {n_: f"{o * 1.0 / cap:.2%} / {o * 0.35 / cap:.2%}" for n_, o in c["orders/year"].items()}
                           for cap in (5_000, 10_000, 25_000, 50_000, 100_000)})
        print(mc.to_string())
        print("(fixed / tiered; disappears when the average order exceeds ~US$ 2k, since the per-share fee applies then)")

        h("5. Fair buy & hold: same execution rules as the strategy")
        C, O = panels(["QQQ"])
        W = pd.DataFrame({"QQQ": 1.0}, index=C.index)
        for st in ("2008-06-10", "2012-01-03"):
            a_ = simulate(W, O, C, start=st, exec="close", cost_bps=0).stats("net")
            b_ = simulate(W, O, C, start=st, exec="next_open", cost_bps=5).stats("net")
            print(f"B&H QQQ since {st}: close/0 bps {a_['cagr']:.3%} (liq. {a_['cagr_liq']:.3%}) · next_open/5 bps {b_['cagr']:.3%} "
                  f"(liq. {b_['cagr_liq']:.3%}) · difference {(a_['cagr'] - b_['cagr']) * 1e4:.1f} bps/year")
        print("=> the choice of execution for the B&H is irrelevant. The asymmetry that matters is TAX (see check_sim_tax §4):")
        print("   the strategy's 'CAGR after tax' × the B&H's 'liquidated', and Sharpe after tax × QQQ's pre-tax Sharpe.")
