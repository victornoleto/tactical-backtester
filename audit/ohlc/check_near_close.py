"""scripts/robust/near_close.py and tbt/intraday.py: does the "15:45 signal → MOC" test measure what it claims to measure?

    python -m audit.ohlc.check_near_close

1. Scale: 15:45 price (15-min bars) × spliced daily close.
2. Short sessions: does the "second-to-last bar before 16:00" fall after the 13:00 close?
3. 700-bar window: how much of the "different signal" is just indicator warm-up (without swapping any price)?
4. Test redone with the full history (the only price swapped is the day's 15:45 one).
5. Execution risk: frequency and cost of the days on which the 15:45 signal differs from the close signal.
"""
import warnings

from audit.infra._common import OUT, h, np, panels, pd, report

from tbt.intraday import near_close
from tbt.sim import simulate
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")
START = "2016-03-01"
LOOKBACK = 700
KEYS = ["qqq_2007", "qld_ftlt", "pop_bot", "beat_v2", "simple_sp500", "blend"]
# short NYSE sessions (close 13:00 ET), 2016-2026
HALF = pd.to_datetime([
    "2016-11-25", "2017-07-03", "2017-11-24", "2018-07-03", "2018-11-23", "2018-12-24", "2019-07-03", "2019-11-29",
    "2019-12-24", "2020-11-27", "2020-12-24", "2021-11-26", "2022-11-25", "2023-07-03", "2023-11-24", "2024-07-03",
    "2024-11-29", "2024-12-24", "2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27"])


def sig_window(spec, C, N, start, lookback, live=True):
    """Como scripts/robust/near_close.py::signal_at_1545 (lookback=None -> full history)."""
    idx = C.index
    i0 = idx.get_loc(C.loc[start:].index[0])
    rows = {}
    for i in range(i0, len(idx)):
        win = C.iloc[(max(0, i - lookback) if lookback else 0):i + 1].copy()
        if live:
            lv = N.iloc[i]
            win.iloc[-1] = lv.where(lv.notna(), win.iloc[-1])
        rows[idx[i]] = spec(win).iloc[-1]
    return pd.DataFrame(rows).T.fillna(0.0)


def run_key(key):
    spec = Spec(SPECS[key]["ids"])
    tick = sorted(spec.tickers())
    C, O = panels(tick)
    N = pd.DataFrame({t: near_close(t) for t in tick}).reindex(C.index)
    Wd = spec(C)
    out = {"key": key, "name": SPECS[key]["name"][:26], "C": C, "O": O, "N": N, "Wd": Wd}
    out["W700_close"] = sig_window(spec, C, N, START, LOOKBACK, live=False)   # same window, WITHOUT swapping prices
    out["W700_live"] = sig_window(spec, C, N, START, LOOKBACK, live=True)     # = scripts/robust/near_close.py
    out["Wfull_live"] = sig_window(spec, C, N, START, None, live=True)        # fix
    return out


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    with report("check_near_close"):
        h("1. Scale and quality of the 15:45 price × daily close")
        tick = sorted(set().union(*[Spec(SPECS[k]["ids"]).tickers() for k in KEYS]))
        C, O = panels(tick, trim=False)
        rows = []
        for t in tick:
            n = near_close(t)
            c = C[t].reindex(n.index)
            ratio = (n / c).dropna()
            r15 = ratio - 1
            half = r15.reindex(HALF).dropna()
            rows.append({"ticker": t, "days": len(ratio), "no 15:45 (NaN)": int(n.reindex(C.loc[START:].index).isna().sum()),
                         "median 15:45/close": ratio.median(), "p1": ratio.quantile(.01), "p99": ratio.quantile(.99),
                         "normal-day std bps": r15.drop(HALF, errors="ignore").std() * 1e4,
                         "short-session std bps": half.std() * 1e4, "n short": len(half),
                         "max |deviation|": r15.abs().max(), "ratio per year (min..max)": f"{ratio.groupby(ratio.index.year).median().min():.4f}..{ratio.groupby(ratio.index.year).median().max():.4f}"})
        sc = pd.DataFrame(rows).set_index("ticker")
        print(sc.round(4).to_string())
        print("=> median ~1.0000 and stable per year: the scale of the adjusted intraday matches the daily one (the")
        print("   comment in near_close.py:54-55 promises a normalization that does not exist, but it is not needed).")

        h("2. Short sessions (close at 13:00 ET)")
        r_all = pd.DataFrame({t: near_close(t) / C[t].reindex(near_close(t).index) - 1 for t in ("SPY", "QQQ", "QLD", "TLT")})
        hd = r_all.reindex(HALF).dropna(how="all")
        print("|15:45/close - 1| in bps: normal days (median) ×  short sessions (median)")
        print(pd.DataFrame({"normal": r_all.drop(HALF, errors="ignore").abs().median() * 1e4,
                            "short": hd.abs().median() * 1e4, "n short": hd.notna().sum()}).round(2).to_string())
        # if the bar used were after the close (after-hours), it should predict the next day's gap
        gap = (panels(["SPY", "QQQ", "QLD", "TLT"], trim=False)[1] /
               panels(["SPY", "QQQ", "QLD", "TLT"], trim=False)[0].shift() - 1).shift(-1)
        print("corr( 15:45/close - 1 , opening gap of the NEXT day ):")
        print(pd.DataFrame({"normal": {t: r_all[t].drop(HALF, errors="ignore").corr(gap[t]) for t in r_all},
                            "short": {t: hd[t].corr(gap[t].reindex(hd.index)) for t in r_all}}).round(3).to_string())
        print("=> tbt/intraday.py:52-55 filters bars up to 16:00 and takes the second-to-last; on a short session the bars between")
        print("   13:00 and 16:00 are after-hours, so the chosen bar would be AFTER the close (look-ahead on ~2 days/year).")
        print("   The cache only stores the final series, without the bars: it cannot be confirmed bar by bar. The sign of the correlation")
        print("   on the 21 short days differs from that of normal days, but with n = 21 this proves nothing. It stays as 'to verify'.")

        h("3-4. Warm-up × 15:45 price (each strategy)")
        with ProcessPoolExecutor(6) as ex:
            res = list(ex.map(run_key, KEYS))
        tab, perf = [], []
        for r in res:
            C, O, Wd = r["C"], r["O"], r["Wd"]
            cols = Wd.columns
            ref = Wd.reindex(r["W700_close"].index)
            d = lambda W: ((W.reindex(columns=cols, fill_value=0) - ref).abs().sum(axis=1) > 0.05)  # noqa: E731
            a, b, c = d(r["W700_close"]), d(r["W700_live"]), d(r["Wfull_live"])
            tab.append({"strategy": r["name"], "days": len(ref),
                        "700 window, WITHOUT swapping price (warm-up only)": a.mean(),
                        "700 window + 15:45 (= REPORT)": b.mean(),
                        "full history + 15:45 (corrected)": c.mean()})
            kw = dict(start=START, cost_bps=5)
            sims = {"ideal close→close": simulate(Wd, O, C, exec="close", rebalance="threshold", min_change=1e-9, **kw),
                    "15:45→MOC (REPORT, 700 window)": simulate(r["W700_live"], O, C, exec="close", rebalance="threshold", min_change=1e-9, **kw),
                    "15:45→MOC (full hist.)": simulate(r["Wfull_live"], O, C, exec="close", rebalance="threshold", min_change=1e-9, **kw),
                    "close→open": simulate(Wd, O, C, exec="next_open", **kw)}
            row = {"strategy": r["name"]}
            for lab, s in sims.items():
                g, n = s.stats("gross"), s.stats("net")
                row[lab] = f"{g['cagr']:.1%} ({n['cagr']:.1%})"
                row["_" + lab] = g["cagr"]
            perf.append(row)
            # 5. execution risk: days on which the 15:45 signal differs from the close signal
            flip = c[c].index
            eq_i = sims["ideal close→close"].gross.equity
            eq_m = sims["15:45→MOC (full hist.)"].gross.equity
            yrs = (eq_i.index[-1] - eq_i.index[0]).days / 365.25
            r["flip"] = {"strategy": r["name"], "days with a different signal/year": len(flip) / yrs,
                         "total cost in CAGR (ideal − 15:45) p.p.": (row["_ideal close→close"] - row["_15:45→MOC (hist. completo)"]) * 100,
                         "gain over close→open p.p.": (row["_15:45→MOC (hist. completo)"] - row["_close→open"]) * 100}
        t = pd.DataFrame(tab).set_index("strategy")
        print("% of days with a target different from the close signal (full history):")
        print(t.map(lambda v: f"{v:.2%}" if isinstance(v, float) else v).to_string())
        print("\nCAGR 2016-03 → 2026-11, gross (after tax):")
        p = pd.DataFrame(perf).set_index("strategy")
        print(p[[c for c in p if not c.startswith("_")]].to_string())
        p.to_csv(OUT / "near_close_fix.csv")

        h("5. Execution risk of the 15:45 signal")
        print(pd.DataFrame([r["flip"] for r in res]).set_index("strategy").round(2).to_string())
