"""Full robustness battery + projection (Monte Carlo) for the shortlist strategies.

    python -m scripts.robust.robustness            # the 7 of the shortlist (SHORTLIST)
    python -m scripts.robust.robustness --only blend --paths 100
    python -m scripts.robust.robustness --only fdn_xlu blend3x_a --out output/portfolio/leveraged_3x

For each strategy (manual execution: signal at the close, order at the open, 15% annual tax):
  maximum history; pre-2012 holdout (outside the window used in the screening); OOS since the author's
  edit; execution delay and costs; parameter perturbation; block permutation;
  PSR/DSR and paired Sharpe difference against QQQ; 3-year windows and regimes; return bootstrap
  (5 and 10 years); synthetic markets running the rule.

Conventions of this version (after the audit in reports/audit.md):
  - the indicators use the full history of each ticker; the panel is only cut afterwards;
  - "CAGR after tax" is always LIQUIDATED at the end (strategy and buy & hold on the same basis);
  - every comparison with QQQ uses the same window and the same tax treatment;
  - "Sharpe − rf" is the Sharpe in excess of the T-bill (BIL).
"""
from __future__ import annotations

import argparse
import html as _h
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from tbt import robust as rb
from tbt.composer import Symphony
from tbt.ohlc import load_panels, risk_free
from tbt.sim import simulate
from tbt.simreport import save_sim_report, t_html

D = Path("data/composer")
OUT = Path("output/robust")

M4 = ["LLhJx8LRrg0HkU7B70ce", "2cuimtTihBBpJgf7FSis", "Jz4pndF9A7Ytw28L6N5M", "XcqkOgXtgLUVKnCtzmMi"]
FDN, YYPT, TQQQ_FTLT, XLU_JNK = ("5zsTUtsM5A6ZLs6dEiaz", "7HIosMN446sOtfEIPsjZ", "wX1peS2PYcI4kzIQavoC",
                                 "jK9s4rxGMrEALEYq5sGv")

SPECS = {
    "simple_sp500": {"name": "Simple S&P 500", "ids": ["LLhJx8LRrg0HkU7B70ce"]},
    "pop_bot": {"name": "Pop Bot (SPY vs BND)", "ids": ["2cuimtTihBBpJgf7FSis"]},
    "beat_v2": {"name": "Beat The Market V2", "ids": ["Jz4pndF9A7Ytw28L6N5M"]},
    "qld_ftlt": {"name": "QLD For The Long Term", "ids": ["XcqkOgXtgLUVKnCtzmMi"]},
    "antichop_qld": {"name": "Anti-chop QLD FTLT", "ids": ["U4MDrI1Gf5YZWOmcDWB2"]},
    "qqq_2007": {"name": "QQQ Since Jan 2007", "ids": ["baeJiuASyGwMZGYRfQmn"]},
    # Generated strategy: equal-weight blend of the 4 simplest (ensemble). The target allocations
    # are summed; at execution, the orders of the four offset each other (less turnover).
    "blend": {"name": "Blend 4 (SimpleSP500+PopBot+BeatV2+QLD FTLT)", "ids": M4},
    # ---- variants with 3x ETFs (scripts/portfolio/leveraged_3x.py)
    "fdn_xlu": {"name": "FDN vs XLU (TQQQ/BIL)", "ids": [FDN]},
    "yypt": {"name": "YYPT TQQQ FTLT Simplified", "ids": [YYPT]},
    "tqqq_ftlt": {"name": "TQQQ For The Long Term", "ids": [TQQQ_FTLT]},
    "xlu_jnk": {"name": "New Signal XLU e JNK (controle)", "ids": [XLU_JNK]},
    "blend3x_a": {"name": "Blend 3x A (Blend 4 + FDN vs XLU)", "ids": M4 + [FDN]},
    "blend3x_b": {"name": "Blend 3x B (Blend 4 + FDN vs XLU + YYPT)", "ids": M4 + [FDN, YYPT]},
    "blend3x_c": {"name": "Blend 3x C (FDN vs XLU + YYPT + TQQQ FTLT)", "ids": [FDN, YYPT, TQQQ_FTLT]},
    # Same signals as Blend 4 (computed on the original assets), one step up in leverage.
    "blend_lev": {"name": "Leveraged Blend 4 (QQQ→QLD, QLD→TQQQ, SPY→SSO)", "ids": M4,
                  "remap": {"QQQ": "QLD", "QLD": "TQQQ", "SPY": "SSO"}},
}
SHORTLIST = ["simple_sp500", "pop_bot", "beat_v2", "qld_ftlt", "antichop_qld", "qqq_2007", "blend"]
VARIANTS_3X = ["fdn_xlu", "yypt", "tqqq_ftlt", "xlu_jnk", "blend3x_a", "blend3x_b", "blend3x_c", "blend_lev"]


class Spec:
    """Picklable weight function: average of the symphonies (with optional per-component overrides).

    remap: {signal ticker: traded ticker}. The indicators are still computed on the original
    assets; only the weight columns are swapped (all at once, without chaining)."""

    def __init__(self, ids, overrides=None, remap=None):
        self.ids = ids
        self.trees = [json.load(open(D / f"{i}_symphony.json", encoding="utf-8")) for i in ids]
        self.overrides = overrides or [None] * len(ids)
        self.remap = remap or {}

    def symphonies(self):
        return [Symphony(t, overrides=o) for t, o in zip(self.trees, self.overrides)]

    def tickers(self):
        return set().union(*[s.tickers() for s in self.symphonies()]) | set(self.remap.values())

    def apply_remap(self, w: pd.DataFrame) -> pd.DataFrame:
        if not self.remap:
            return w
        new: dict = {}
        for c in w.columns:
            t = self.remap.get(c, c)
            new[t] = new[t] + w[c] if t in new else w[c]
        return pd.DataFrame(new)

    def __call__(self, C: pd.DataFrame) -> pd.DataFrame:
        out = None
        for s in self.symphonies():
            w = s.weights(C) / len(self.ids)
            out = w if out is None else out.add(w, fill_value=0.0)
        return self.apply_remap(out.fillna(0.0))


def prepare(key: str) -> SimpleNamespace:
    """Panels, weights and dates of a SPECS strategy. The weights are computed on the full history
    of each ticker (`Cf`) and only then cut at the first day on which all exist."""
    sd = SPECS[key]
    spec = Spec(sd["ids"], remap=sd.get("remap"))
    Cf, Of, first = load_panels(spec.tickers() | {"QQQ", "SPY"})
    W = spec(Cf).loc[first:]
    C, O = Cf.loc[first:], Of.loc[first:]
    cat = {h["symphony_id"]: h for h in json.load(open(D / "catalog.json", encoding="utf-8"))}
    edits = [cat[i].get("last_semantic_update_at") for i in sd["ids"] if i in cat]
    oos = pd.Timestamp(max(edits), unit="ms").normalize() if edits and all(edits) else pd.Timestamp("2024-03-27")
    return SimpleNamespace(key=key, name=sd["name"], spec=spec, Cf=Cf, first=first, C=C, O=O, W=W,
                           start=C.index[260], oos=oos, ids=sd["ids"], remap=sd.get("remap"))


def _fmt(df: pd.DataFrame, pct_cols=(), f2_cols=()) -> pd.DataFrame:
    out = df.copy().astype(object)
    for c in df.columns:
        if c in f2_cols or (not pct_cols and df[c].abs().max() > 3):
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:.2f}")
        elif c in pct_cols or not f2_cols:
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:.1%}")
    return out


def _sh(r: pd.Series, rf: pd.Series | None = None) -> float:
    x = r.dropna() if rf is None else (r - rf.reindex(r.index)).dropna()
    return float(x.mean() / x.std() * np.sqrt(252)) if len(x) > 2 and x.std() > 0 else np.nan


def trial_sharpes() -> dict[str, np.ndarray]:
    """After-tax Sharpes of the trials, for the DSR: the screening (395) and the whole universe (~1,900)."""
    out = {}
    for lab, path in (("screening", "output/composer/composer_screen_all.csv"), ("universe", "output/composer/composer_screen_full.csv")):
        if Path(path).exists():
            x = pd.read_csv(path)["net_sharpe"].dropna().to_numpy()
            out[lab] = x[np.isfinite(x)]
    return out


def run_one(key: str, n_paths: int, n_boot: int, n_perm: int, n_pert: int, out: str | None = None) -> dict:
    out = Path(out) if out else OUT
    out.mkdir(parents=True, exist_ok=True)
    p = prepare(key)
    spec, name, C, O, W, start, oos = p.spec, p.name, p.C, p.O, p.W, p.start, p.oos
    rf = risk_free(C.index)
    res: dict = {"key": key, "name": name, "start": start.date(), "oos_start": oos.date()}
    html = f"<p class='sub'>Components:  {', '.join(p.ids)}{' · asset swap ' + str(p.remap) if p.remap else ''} · " \
           f"history {start.date()} → {C.index[-1].date()} · OOS (after the author's last edit) since {oos.date()}</p>"

    # ---- 1. history, pre-2012 holdout, OOS (strategy and QQQ over the same window and on the same tax basis)
    S = lambda w=W, s=start, e=None, **kw: simulate(w, O, C, start=s, end=e, **{"exec": "next_open", **kw})  # noqa: E731
    main = S(name=f"{name} (close→open)")
    Wq = pd.DataFrame({"QQQ": 1.0}, index=C.index)
    bh = simulate(Wq, O, C, start=start, exec="close", cost_bps=0, name="B&H QQQ")
    bh_spy = simulate(pd.DataFrame({"SPY": 1.0}, index=C.index), O, C, start=start, exec="close", cost_bps=0,
                      name="B&H SPY")
    per_rows = []
    for lab, a, b in (("Full history", start, None), ("Holdout pre-2012 (outside the screening)", start, "2011-12-31"),
                      ("Screening 2012 → edit", "2012-01-03", oos), ("OOS actual (after the edit)", oos, None)):
        if pd.Timestamp(a) >= pd.Timestamp(b or C.index[-1]) or (b and pd.Timestamp(b) < start):
            continue
        a = max(pd.Timestamp(a), start)
        if len(C.loc[a:b]) < 60:
            continue
        for nm, w in ((name, W), ("B&H QQQ", Wq)):
            ex = "next_open" if nm == name else "close"
            s = simulate(w, O, C, start=a, end=b, exec=ex, cost_bps=5 if nm == name else 0)
            g, n = s.stats("gross", rf), s.stats("net", rf)
            per_rows.append({"period": lab, "strategy": nm, "from": a.date(), "CAGR": g["cagr"],
                             "CAGR after tax (liq.)": n["cagr_liq"], "Sharpe": g["sharpe"], "Sharpe − rf": g["sharpe_rf"],
                             "Sharpe after tax − rf": n["sharpe_rf"], "Sortino": g["sortino"],
                             "Max DD": g["max_dd"], "Calmar": g["calmar"]})
    per = pd.DataFrame(per_rows)
    res["periods"] = per
    per.to_csv(out / f"{key}_periods.csv", index=False)
    pshow = per.copy()
    for c in ("CAGR", "CAGR after tax (liq.)", "Max DD"):
        pshow[c] = pshow[c].map(lambda v: f"{v:.1%}")
    for c in ("Sharpe", "Sharpe − rf", "Sharpe after tax − rf", "Sortino", "Calmar"):
        pshow[c] = pshow[c].map(lambda v: f"{v:.2f}")
    html += ("<h2>1. By period</h2><p class='sub'>Strategy and QQQ over the same window, both liquidated after tax at the end. "
             "The OOS period was used in choosing the shortlist (it entered the screening score), so it is not out of "
             "sample for our selection.</p>" + t_html(pshow, index=False))

    # ---- 2. execution: delay and cost
    rows = []
    variants = {"close (Composer)": dict(exec="close", rebalance="threshold", min_change=1e-9),
                "close→open (manual)": dict(exec="next_open"),
                "close→close+1": dict(exec="close", shift=1),
                "close→open+1 (1-day delay)": dict(exec="next_open", shift=1)}
    for lab, v in variants.items():
        sh = v.pop("shift", 0)
        w = W.shift(sh).fillna(0.0) if sh else W
        for cost in (0, 5, 10, 20, 50):
            s = simulate(w, O, C, start=start, cost_bps=cost, **v)
            g, n = s.stats("gross"), s.stats("net")
            rows.append({"execution": lab, "cost bps": cost, "CAGR": g["cagr"], "CAGR after tax (liq.)": n["cagr_liq"],
                         "Sharpe": g["sharpe"], "Max DD": g["max_dd"]})
        v["shift"] = sh
    ex = pd.DataFrame(rows)
    res["exec"] = ex
    ex.to_csv(out / f"{key}_exec.csv", index=False)
    eshow = ex.copy()
    for c in ("CAGR", "CAGR after tax (liq.)", "Max DD"):
        eshow[c] = eshow[c].map("{:.1%}".format)
    eshow["Sharpe"] = eshow["Sharpe"].map("{:.2f}".format)
    html += "<h2>2. Execution (delay × cost)</h2>" + t_html(eshow, index=False)

    # ---- 3. parameter perturbation
    rng = np.random.default_rng(1)
    pr = []
    for _ in range(n_pert):
        ovs = [rb.perturb_overrides(s, rng) for s in spec.symphonies()]
        w2 = Spec(spec.ids, ovs, remap=spec.remap)(p.Cf).loc[p.first:]
        g = simulate(w2, O, C, start=start, exec="next_open", with_net=False).stats("gross")
        pr.append({"cagr": g["cagr"], "sharpe": g["sharpe"], "max_dd": g["max_dd"]})
    pr = pd.DataFrame(pr)
    g0 = main.stats("gross")
    res["pert"] = {"orig_sharpe": g0["sharpe"], "p5_sharpe": pr.sharpe.quantile(.05),
                   "med_sharpe": pr.sharpe.median(), "frac_better": (pr.sharpe >= g0["sharpe"]).mean(),
                   "med_cagr": pr.cagr.median(), "p5_cagr": pr.cagr.quantile(.05), "p5_dd": pr.max_dd.quantile(.05)}
    q = pr.quantile([.05, .25, .5, .75, .95])
    html += (f"<h2>3. Parameter perturbation ({n_pert} variants)</h2><p>Windows ±20%, RSI ±5 pts, other "
             f"thresholds ±25%, all at the same time. Original: Sharpe {g0['sharpe']:.2f}, CAGR {g0['cagr']:.1%}. "
             f"Variants with Sharpe ≥ original: {res['pert']['frac_better']:.0%} (near 50% = no fine-tuning; "
             f"near 0% = hand-picked parameters).</p>" + t_html(_fmt(q, f2_cols=("sharpe",))))

    # ---- 4. block permutation
    perm = rb.permutation_test(W, O, C, start=start, n_perm=n_perm)
    res["perm"] = perm
    html += ("<h2>4. Permutation test (random timing with the same exposure)</h2>"
             f"<p>Real Sharpe {perm['sharpe_real']:.2f} · median of the permutations {perm['sharpe_perm_median']:.2f} "
             f"(p95 {perm['sharpe_perm_p95']:.2f}) · <b>p-value {perm['p_value_sharpe']:.3f}</b>. Real CAGR "
             f"{perm['cagr_real']:.1%} vs median {perm['cagr_perm_median']:.1%} (p {perm['p_value_cagr']:.3f}). "
             "<b>Not evidence in favor:</b> for a rule chosen by performance, a low p is expected (half of the "
             "non-chosen symphonies also pass). It only serves to discard a rule with a high p.</p>")

    # ---- 5. PSR / DSR / paired Sharpe difference
    r_net = main.net.equity.pct_change().dropna()
    r_q = bh.gross.equity.pct_change().dropna()
    q_sh = r_q.mean() / r_q.std() * np.sqrt(252)
    res["psr_vs_qqq"] = rb.psr(r_net, q_sh)
    res["psr_0"] = rb.psr(r_net, 0)
    res["dsr"] = {}
    dsr_txt = []
    for lab, trials in trial_sharpes().items():
        d = rb.deflated_sharpe(r_net, n_trials=len(trials), trial_sharpes_annual=trials)
        res["dsr"][lab] = {**d, "n": len(trials)}
        dsr_txt.append(f"among {len(trials)} of the {lab}: Sharpe expected by chance {d['sharpe_expected_by_chance']:.2f} → "
                       f"<b>DSR = {d['DSR']:.3f}</b>")
    diff = rb.sharpe_diff_test(r_net, r_q)
    ci = rb.sharpe_ci(r_net)
    res["sharpe_diff"] = diff
    res["sharpe_ci"] = ci
    html += ("<h2>5. Sharpe: probabilistic, deflated and paired difference against QQQ</h2>"
             f"<p>Sharpe after tax {ci[0]:.2f} (95% CI [{ci[1]:.2f}; {ci[2]:.2f}]) · PSR(Sharpe&gt;0) = {res['psr_0']:.3f} · "
             f"PSR(Sharpe &gt; QQQ {q_sh:.2f}) = {res['psr_vs_qqq']:.3f}.<br>Deflated Sharpe, " + "; ".join(dsr_txt) +
             " (≥ 0.95 = robust; the value depends heavily on N and on the dispersion of the trials).<br>"
             f"Paired Sharpe difference (strategy after tax − QQQ): {diff['diff']:+.2f}, 95% CI "
             f"[{diff['ic95'][0]:+.2f}; {diff['ic95'][1]:+.2f}], P(diff &gt; 0) = {diff['p_dif_pos']:.2f}, "
             f"p (Jobson-Korkie-Memmel) = {diff['p_jkm']:.3f}. The whole history is in-sample for the author.</p>")

    # ---- 6. 3-year windows and regimes
    roll = rb.rolling_vs(main.net.equity, bh.gross.equity)
    res["roll_win"] = float((roll["strategy"] > roll["benchmark"]).mean()) if len(roll) else np.nan
    res["roll_min"] = float(roll["strategy"].min()) if len(roll) else np.nan
    reg = rb.regime_table({name: main.gross.equity, "B&H QQQ": bh.gross.equity, "B&H SPY": bh_spy.gross.equity})
    res["regimes"] = reg
    reg.to_csv(out / f"{key}_regimes.csv")
    html += (f"<h2>6. Stability</h2><p>Rolling 3-year windows (after tax) in which the strategy beat QQQ: "
             f"<b>{res['roll_win']:.0%}</b> · worst 3-year window: {res['roll_min']:.1%} per year.</p>"
             "<h3>Return by regime</h3>" + t_html(_fmt(reg)))

    # ---- 7. return bootstrap (future)
    rets = pd.DataFrame({"strategy after tax": main.net.equity.pct_change(), "QQQ": bh.gross.equity.pct_change(),
                         "SPY": bh_spy.gross.equity.pct_change()}).iloc[1:]
    boot = {}
    for yrs in (5, 10):
        dist = rb.bootstrap_returns(rets, years=yrs, n_paths=n_boot, seed=yrs)
        pd.concat({k: v for k, v in dist.items()}, axis=1).to_csv(out / f"{key}_boot{yrs}.csv", index=False)
        sm = rb.summarize_mc(dist, "strategy after tax", "QQQ", years=yrs)
        boot[yrs] = sm
        html += (f"<h2>7. Monte Carlo: return bootstrap, next {yrs} years ({n_boot} paths)</h2>"
                 "<p>Resamples blocks (mean of 20 days) of the real history of the strategy and QQQ together. "
                 "Preserves crises and correlation, but assumes the future looks like the past of the "
                 "strategy itself, which was chosen for having done well. It is a ceiling.</p>"
                 + t_html(_fmt(sm, f2_cols=("Sharpe median",))))
    res["boot"] = boot

    # ---- 8. synthetic markets (runs the rule on invented histories)
    syn = rb.synthetic_test(spec, O, C, years=10, n_paths=n_paths, seed=7)
    syn.to_csv(out / f"{key}_synth.csv", index=False)
    pr.to_csv(out / f"{key}_pert.csv", index=False)
    main.net.equity.to_frame("net").join(main.gross.equity.rename("gross")).join(
        bh.gross.equity.rename("qqq")).to_csv(out / f"{key}_equity.csv")
    ss = rb.summarize_synth(syn)
    res["synth"] = ss
    html += (f"<h2>8. Monte Carlo: synthetic markets ({n_paths} paths of 10 years, 20-day blocks)</h2>"
             "<p>Generates artificial OHLC for all the assets together (blocks of overnight gaps and intraday returns "
             "from the real history, in a new order) and runs the strategy from scratch, with execution at the open and tax. "
             "Tests whether the RULE works on market sequences that never existed. Strategy and B&amp;H are "
             "annualized over the same year basis.</p>" + t_html(_fmt(ss, f2_cols=())))

    sims = [main, bh, bh_spy]
    rp = save_sim_report(sims, out / f"{key}.html", title=f"Robustness: {name}", extra_html=html, main=0)
    main.net.ledger.to_csv(out / f"{key}_orders.csv", index=False)
    res["report"] = rp.name
    res["main_stats_gross"] = main.stats("gross", rf)
    res["main_stats_net"] = main.stats("net", rf)
    res["qqq_stats_net"] = bh.stats("net", rf)
    return res


def summary_rows(results) -> pd.DataFrame:
    rows = []
    for r in results:
        g, n, qn_ = r["main_stats_gross"], r["main_stats_net"], r["qqq_stats_net"]
        b10 = r["boot"][10].loc["strategy after tax"]
        ss = r["synth"]["strategy"]
        per = r["periods"]

        def cell(period, strat, col):
            x = per[(per["period"].str.startswith(period)) & (per["strategy"] == strat)]
            return x[col].iloc[0] if len(x) else np.nan

        dsr = r["dsr"]
        rows.append({
            "key": r["key"], "strategy": r["name"], "report": r["report"], "since": r["start"],
            "CAGR": g["cagr"], "CAGR after tax (curve)": n["cagr"], "CAGR after tax (liq.)": n["cagr_liq"],
            "QQQ: CAGR after tax (liq.)": qn_["cagr_liq"],
            "Sharpe after tax": n["sharpe"], "Sharpe after tax − rf": n["sharpe_rf"], "QQQ: Sharpe − rf": qn_["sharpe_rf"],
            "Max DD": g["max_dd"], "QQQ: Max DD": qn_["max_dd"], "worst year after tax": n["worst_year"],
            "turns/year": g["rotations_yr"], "orders/year": g["orders_yr"],
            "pre-2012 holdout CAGR": cell("Holdout", r["name"], "CAGR"),
            "QQQ: pre-2012 holdout CAGR": cell("Holdout", "B&H QQQ", "CAGR"),
            "OOS since": r["oos_start"],
            "OOS CAGR after tax (liq.)": cell("OOS", r["name"], "CAGR after tax (liq.)"),
            "QQQ: OOS CAGR after tax (liq.)": cell("OOS", "B&H QQQ", "CAGR after tax (liq.)"),
            "OOS Sharpe − rf": cell("OOS", r["name"], "Sharpe − rf"),
            "QQQ: OOS Sharpe − rf": cell("OOS", "B&H QQQ", "Sharpe − rf"),
            "perturb.: Sharpe p5": r["pert"]["p5_sharpe"], "perturb.: % ≥ original": r["pert"]["frac_better"],
            "permutation p": r["perm"]["p_value_sharpe"], "PSR > QQQ": r["psr_vs_qqq"],
            "DSR (screening)": dsr.get("screening", {}).get("DSR", np.nan),
            "DSR (universe)": dsr.get("universe", {}).get("DSR", np.nan),
            "Sharpe − QQQ paired": r["sharpe_diff"]["diff"], "Sharpe − QQQ p (JK-M)": r["sharpe_diff"]["p_jkm"],
            "3y: % windows > QQQ": r["roll_win"],
            "MC10y CAGR p5": b10["CAGR p5"], "MC10y CAGR median": b10["CAGR median"],
            "MC10y P(>QQQ gross)": b10["P(beat benchmark on CAGR)"],
            "MC10y P(>QQQ liq. after tax)": b10["P(beat benchmark liquidated after tax)"],
            "MC10y P(DD < −40%)": b10["P(DD worse than -40%)"],
            "synthetic20 CAGR after tax median": ss["CAGR after tax (liq.) median"],
            "synthetic20 P(>B&H)": ss["P(beat B&H on CAGR)"],
            "synthetic20 P(after tax > B&H after tax)": ss["P(beat B&H on CAGR after tax)"],
            "synthetic20 DD median": ss["Max DD median"], "synthetic20 P(DD < B&H)": ss["P(DD smaller than B&H)"],
        })
    return pd.DataFrame(rows)


F2 = ("Sharpe after tax", "Sharpe after tax − rf", "QQQ: Sharpe − rf", "OOS Sharpe − rf", "QQQ: OOS Sharpe − rf",
      "turns/year", "orders/year", "perturb.: Sharpe p5", "permutation p", "PSR > QQQ", "DSR (screening)",
      "DSR (universe)", "Sharpe − QQQ paired", "Sharpe − QQQ p (JK-M)")


def write_index(sm: pd.DataFrame, out: Path, title: str):
    show = pd.DataFrame({"strategy": [f'<a href="{r}">{_h.escape(n)}</a>' for r, n in zip(sm["report"], sm["strategy"])]})
    for c in sm.columns[3:]:
        if c in ("since", "OOS since"):
            show[c] = sm[c].astype(str).values
        else:
            show[c] = sm[c].map(lambda v, c=c: "" if pd.isna(v) else (f"{v:.2f}" if c in F2 else f"{v:.1%}")).values
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{_h.escape(title)}</title>
<style>body{{background:#fcfcfb;color:#0b0b0b;font:14px/1.45 system-ui,sans-serif;padding:24px 16px;max-width:1700px;margin:auto}}
.wrap{{overflow-x:auto}} table.t{{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:12.5px}}
.t th,.t td{{padding:5px 8px;border-bottom:1px solid #e6e5e0;text-align:right;white-space:nowrap}} .t td:first-child{{text-align:left}}
.t th{{color:#52514e}} a{{color:#2a78d6}} .sub{{color:#52514e;max-width:1000px}}</style></head><body>
<h1>{_h.escape(title)}</h1>
<p class="sub">Execution close→open, 5 bps, 15% tax on the realized annual profit. "CAGR after tax (liq.)" liquidates everything at the
end and pays the pending tax and the tax on the unrealized gain, for the strategy and QQQ. "Sharpe − rf" is in excess of the T-bill.
The "QQQ:" columns show buy &amp; hold over the same window.</p>
<div class="wrap">{show.to_html(classes="t", border=0, index=False, escape=False)}</div></body></html>"""
    (out / "index.html").write_text(doc, encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--paths", type=int, default=200, help="synthetic paths")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--perm", type=int, default=300)
    ap.add_argument("--pert", type=int, default=100)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    keys = a.only or SHORTLIST
    with ProcessPoolExecutor(min(a.jobs, len(keys))) as ex:
        results = list(ex.map(run_one, keys, [a.paths] * len(keys), [a.boot] * len(keys), [a.perm] * len(keys),
                              [a.pert] * len(keys), [str(out)] * len(keys)))
    sm = summary_rows(results)
    write_index(sm, out, "Robustness and projection (close→open execution, 15% tax)")
    sm.to_csv(out / "summary.csv", index=False)
    pd.set_option("display.width", 250)
    print(sm.drop(columns=["report"]).round(3).T.to_string())
    print("Report:", (out / "index.html").resolve())


if __name__ == "__main__":
    main()
