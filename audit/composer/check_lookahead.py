"""Look-ahead and warm-up in the Composer interpreter and in the native strategies.

    python -m audit.composer.check_lookahead

1. Truncation: weights computed with data only up to t must equal the weights at t computed with the
   full history. If any future data is used, the equality breaks.
2. Warm-up: do the weights at t depend on WHERE the history starts? (RSI via ewm without an SMA seed)
"""
import json
import warnings

from audit.infra._common import COMPOSER, h, np, panels, pd, report

from tbt.composer import Symphony
from tbt.sim import simulate
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")


def trunc_test(fn, C, n_dates=25, seed=0, min_i=600):
    rng = np.random.default_rng(seed)
    Wf = fn(C)
    bad = 0
    its = sorted(rng.choice(np.arange(min_i, len(C)), size=min(n_dates, len(C) - min_i), replace=False))
    for i in its:
        wt = fn(C.iloc[:i + 1]).iloc[-1]
        d = (wt.reindex(Wf.columns, fill_value=0.0) - Wf.iloc[i]).abs().sum()
        bad += d > 1e-9
    return bad, len(its)


with report("check_lookahead"):
    h("1. Truncation test (look-ahead): shortlist")
    for key, sp in SPECS.items():
        spec = Spec(sp["ids"])
        C, _ = panels(spec.tickers())
        bad, n = trunc_test(spec, C)
        print(f"{sp['name'][:40]:40s} dates with different weights: {bad}/{n}")

    h("1b. Truncation: random sample of 60 symphonies from the universe (includes filter, inverse-vol, groups, periodic)")
    full = pd.read_csv("output/composer/composer_screen_full.csv")
    ok = full[full["error"].isna() & (full["nodes"] <= 400)]
    tot_bad, tot_n, fails = 0, 0, []
    for sid in ok.sample(60, random_state=1)["id"]:
        tree = json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8"))
        sym = Symphony(tree)
        C, _ = panels(sym.tickers())
        bad, n = trunc_test(lambda c: Symphony(tree).weights(c), C, n_dates=8, min_i=min(600, len(C) - 20))
        tot_bad, tot_n = tot_bad + bad, tot_n + n
        if bad:
            fails.append((sid, tree.get("rebalance"), bad, n))
    print(f"dates with different weights: {tot_bad}/{tot_n} · symphonies with any difference: {len(fails)}")
    for f in fails[:10]:
        print("  ", f)

    h("1c. Truncation: native strategies (tbt/strategy.py)")
    from tbt import strategy as st
    from tbt.data import load_prices
    P = load_prices()
    for cls in (st.SMARegime, st.MACross, st.RSIDipInTrend, st.MACDTrend, st.DonchianBreakout, st.LeverageLadder,
                st.VolTarget):
        s = cls()
        bad, n = trunc_test(lambda p, s=s: s.weights(p), P, n_dates=15, min_i=1500)
        print(f"{cls.__name__:20s} dates with different weights: {bad}/{n}")

    h("2. Warm-up: do the weights change with the start of the history?")
    print("Compare 3 ways of computing the SAME weights, evaluated from start = C.index[260] (as the project does):")
    print("  A) project: panel cut at the 1st day on which all tickers exist")
    print("  B) full panel: each indicator uses the whole history of its ticker")
    print("  C) panel cut 2 years AFTER the common start (simulates having less history)")
    rows = []
    for key, sp in SPECS.items():
        spec = Spec(sp["ids"])
        C, O = panels(spec.tickers())
        Cf, Of = panels(spec.tickers(), trim=False)
        start = C.index[260]
        Wa = spec(C)
        Wb = spec(Cf).loc[C.index[0]:].reindex(columns=Wa.columns, fill_value=0.0)
        late = C.index[504]
        Wc = spec(C.loc[late:]).reindex(columns=Wa.columns, fill_value=0.0)
        dab = ((Wa - Wb).abs().sum(axis=1).loc[start:] > 0.05)
        st_c = C.index[504 + 260]
        dac = ((Wa.loc[st_c:] - Wc.loc[st_c:]).abs().sum(axis=1) > 0.05)
        sa = simulate(Wa, O, C, start=start, exec="next_open").stats("net")
        sb = simulate(Wb, O, C, start=start, exec="next_open").stats("net")
        first2y = dab.iloc[:504].mean()
        rows.append({"strategy": sp["name"][:28], "common start": C.index[0].date(), "start": start.date(),
                     "A≠B % days": dab.mean(), "A≠B % days (first 2 years)": first2y, "last day A≠B": (dab[dab].index.max().date() if dab.any() else "-"),
                     "A≠C % days": dac.mean(), "last day A≠C": (dac[dac].index.max().date() if dac.any() else "-"),
                     "CAGR after tax A": sa["cagr"], "CAGR after tax B": sb["cagr"], "Sharpe after tax A": sa["sharpe"],
                     "Sharpe after tax B": sb["sharpe"], "MaxDD A": sa["max_dd"], "MaxDD B": sb["max_dd"]})
    df = pd.DataFrame(rows).set_index("strategy")
    show = df.copy().astype(object)
    for c in df:
        if "%" in c or "CAGR" in c or "MaxDD" in c:
            show[c] = df[c].map("{:.1%}".format)
        elif "Sharpe" in c:
            show[c] = df[c].map("{:.2f}".format)
    print(show.T.to_string())
    df.to_csv("audit/out/warmup.csv")

    h("2b. Pop Bot: for how long does RSI200 depend on the starting point?")
    from tbt import indicators as ind
    Cf, _ = panels(["IEF", "TLT", "SPY", "BND"], trim=False)
    C, _ = panels(["IEF", "TLT", "SPY", "BND"])
    for t, n in (("IEF", 200), ("TLT", 200), ("SPY", 60)):
        a, b = ind.rsi(C[t], n), ind.rsi(Cf[t].dropna(), n).reindex(C.index)
        d = (a - b).abs()
        print(f"RSI{n}({t}): |trimmed panel - full history| in RSI points: "
              + " · ".join(f"{k} bars: {d.iloc[k]:.2f}" for k in (260, 500, 700, 1000, 1500) if k < len(d)))
    print("seed weight in the ewm(alpha=1/n) after k bars = (1-1/n)^k: "
          + " · ".join(f"n=200,k={k}: {(1 - 1 / 200) ** k:.3f}" for k in (260, 700, 1000, 2000)))
