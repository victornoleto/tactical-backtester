"""Table 6.1 of the REPORT redone with the corrections that change numbers:
  - indicators with the full history of each ticker (as Composer does), instead of the trimmed panel;
  - tax of the last year and of the unrealized gain included (liquidated CAGR), as in buy & hold;
  - Sharpe in excess of the T-bill.

    python -m audit.method.table61
"""
import json
import warnings

from audit.infra._common import OUT, catalog, h, np, panels, pd, report

from tbt.sim import simulate
from audit.method.rf_costs import rf_series
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")


def shp(r, rf=None):
    x = r.dropna() if rf is None else (r - rf.reindex(r.index)).dropna()
    return x.mean() / x.std() * np.sqrt(252)


with report("table61"):
    cat = catalog()
    rows = []
    for key, sp in SPECS.items():
        spec = Spec(sp["ids"])
        C, O = panels(spec.tickers() | {"QQQ", "SPY"})
        Cf, _ = panels(spec.tickers() | {"QQQ", "SPY"}, trim=False)
        start = C.index[260]
        oos = max(pd.Timestamp(cat[i]["last_semantic_update_at"], unit="ms").normalize() for i in sp["ids"])
        rf = rf_series(C.index)
        Wa = spec(C)
        Wb = spec(Cf).loc[C.index[0]:]
        bh = pd.DataFrame({"QQQ": 1.0}, index=C.index)
        r = {"strategy": sp["name"][:22], "since": start.date(), "OOS since": oos.date()}
        for lab, W in (("REPORT", Wa), ("corrected", Wb)):
            s = simulate(W, O, C, start=start, exec="next_open")
            g, n = s.stats("gross"), s.stats("net")
            rn = s.net.equity.pct_change().iloc[1:]
            ho = simulate(W, O, C, start=start, end="2011-12-31", exec="next_open")
            so = simulate(W, O, C, start=oos, exec="next_open")
            r[f"CAGR after tax [{lab}]"] = n["cagr"] if lab == "REPORT" else n["cagr_liq"]
            r[f"Sharpe after tax [{lab}]"] = shp(rn) if lab == "REPORT" else shp(rn, rf)
            r[f"Max DD [{lab}]"] = g["max_dd"]
            r[f"holdout pre-2012 CAGR [{lab}]"] = ho.stats("gross")["cagr"]
            r[f"OOS CAGR [{lab}]"] = so.stats("gross")["cagr"]
            r[f"OOS Sharpe [{lab}]"] = so.stats("gross")["sharpe"] if lab == "REPORT" else shp(so.gross.equity.pct_change().iloc[1:], rf)
        b = simulate(bh, O, C, start=start, exec="close", cost_bps=0)
        bo = simulate(bh, O, C, start=oos, exec="close", cost_bps=0)
        bho = simulate(bh, O, C, start=start, end="2011-12-31", exec="close", cost_bps=0)
        r["QQQ: CAGR liq."] = b.stats("net")["cagr_liq"]
        r["QQQ: Sharpe − rf"] = shp(b.gross.equity.pct_change().iloc[1:], rf)
        r["QQQ: Max DD"] = b.stats("gross")["max_dd"]
        r["QQQ: holdout pre-2012"] = bho.stats("gross")["cagr"]
        r["QQQ: OOS CAGR"] = bo.stats("gross")["cagr"]
        r["QQQ: OOS Sharpe − rf"] = shp(bo.gross.equity.pct_change().iloc[1:], rf)
        rows.append(r)
    df = pd.DataFrame(rows).set_index("strategy")
    df.to_csv(OUT / "table61.csv")
    show = df.copy().astype(object)
    for c in df.columns[2:]:
        show[c] = df[c].map("{:.2f}".format if "Sharpe" in c else "{:.1%}".format)
    h("Table 6.1: REPORT × corrected (close→open, 5 bps, 15% tax)")
    print(show.T.to_string())
    print("\n[REPORT]    = as in the report: trimmed panel, after-tax curve CAGR, Sharpe with rf = 0.")
    print("[corrected] = indicators with full history, liquidated CAGR (includes pending and unrealized tax), Sharpe − T-bill.")
    print("QQQ        = buy & hold on the same window of each strategy, liquidated after tax at the end.")
