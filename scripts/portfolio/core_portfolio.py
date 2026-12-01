"""Total portfolio with the user's long-term core: "return stacked" ETFs (GDE, RSST, RSSY, RSSX)
and factor ETFs (SPMO, AVUV), plus a 10–30% tactical sleeve.

    python -m scripts.portfolio.core_portfolio calib       # model of each ETF × real ETF; exposure of each core
    python -m scripts.portfolio.core_portfolio port        # sleeve × rebalancing grid, risk and Monte Carlo
    python -m scripts.portfolio.core_portfolio contrib     # allocation by monthly contributions (without selling to rebalance)
    python -m scripts.portfolio.core_portfolio html        # output/portfolio/core/core_portfolio.html

These ETFs are new (GDE 2022, RSST 2023, RSSY 2024, RSSX 2025; AVUV 2019), so before launch each
one is rebuilt from its components:

    return = Σ L_i × return of component i − (Σ L_i − 1) × interest − drag

with two drag models: "structural" (zero: only what is in the prospectus) and "calibrated" (the mean
difference between the model and the real ETF over the period in which it exists). From launch onwards it uses the real ETF.
Outputs in output/portfolio/core/.
"""
from __future__ import annotations

import argparse
import html as _h
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from tbt import portfolio as pf
from tbt.ohlc import ROOT, fetch_yf, load_panels, risk_free
from scripts.portfolio.leveraged_3x import CSS, POLICIES, PORT_KEYS, SHORT, SLEEVES, P, _port_job, _tbl, common_start

OUT = Path("output/portfolio/core")
PROXY = ROOT / "data" / "proxy"
CORES = {
    "A: 55 GDE / 45 RSST": {"GDE": 0.55, "RSST": 0.45},
    "B: 30 RSST / 30 GDE / 20 SPMO / 20 AVUV": {"RSST": 0.30, "GDE": 0.30, "SPMO": 0.20, "AVUV": 0.20},
    "C: 20 RSST / 10 RSSY / 20 GDE / 10 RSSX / 25 SPMO / 15 AVUV":
        {"RSST": 0.20, "RSSY": 0.10, "GDE": 0.20, "RSSX": 0.10, "SPMO": 0.25, "AVUV": 0.15},
}
MAIN = "B: 30 RSST / 30 GDE / 20 SPMO / 20 AVUV"
# ETF: {component: leverage}. TREND, CARRY, GLDBTC and MOM are series built in legs().
STACK = {"GDE": {"SPY": 0.9, "GLD": 0.9}, "RSST": {"SPY": 1.0, "TREND": 1.0}, "RSSY": {"SPY": 1.0, "CARRY": 1.0},
         "RSSX": {"SPY": 1.0, "GLDBTC": 1.0}, "SPMO": {"MOM": 1.0}, "AVUV": {"VBR": 1.0}}
# SPMO traded very little until 2017 (daily correlation with SPY of 0.1–0.4): only used from 2018 onwards.
REAL_FROM = {"SPMO": "2018-01-02"}
DESC = {"GDE": "0.9 × S&P 500 + 0.9 × gold", "RSST": "1 × S&P 500 + 1 × managed futures (trend)",
        "RSSY": "1 × S&P 500 + 1 × futures carry (no proxy: zero excess)",
        "RSSX": "1 × S&P 500 + 1 × gold/bitcoin", "SPMO": "MTUM (momentum); before 2013, SPY",
        "AVUV": "VBR (small value)"}
KIND = {"SPY": "equities", "MOM": "equities", "VBR": "equities", "GLD": "gold", "TREND": "trend", "CARRY": "carry",
        "GLDBTC": "gold/bitcoin"}
AP_KEYS = ["blend", "blend3x_a", "blend_lev", "blend3x_c", "tqqq_ftlt", "bh_tqqq"]


def _yf(name: str) -> pd.Series:
    """Adjusted close from yfinance, cached (managed futures funds and bitcoin, which Alpaca does not have)."""
    PROXY.mkdir(parents=True, exist_ok=True)
    f = PROXY / f"{name}.csv"
    if not f.exists():
        fetch_yf(name)[["close"]].to_csv(f)
    return pd.read_csv(f, index_col=0, parse_dates=True)["close"]


@lru_cache(maxsize=None)
def legs() -> tuple[pd.DataFrame, pd.Series, float]:
    """Daily returns of each component, the daily interest rate and the bitcoin weight in the RSSX gold/bitcoin leg."""
    C, _, _ = load_panels(["SPY", "GLD", "VBR", "MTUM", "DBMF", "BIL", "RSSX"])
    idx = C.index
    rf = risk_free(idx)
    R = C.pct_change()
    mf = pd.concat([_yf(t).reindex(idx).ffill().pct_change() for t in ("AQMIX", "ASFYX")], axis=1).mean(axis=1)
    btc = _yf("BTC-USD").reindex(idx, method="ffill").pct_change()
    L = pd.DataFrame({"SPY": R["SPY"], "GLD": R["GLD"], "VBR": R["VBR"]})
    L["TREND"] = R["DBMF"].where(R["DBMF"].notna(), mf)          # DBMF since 2019; before that, mean of AQMIX and ASFYX
    L["CARRY"] = rf
    L["MOM"] = R["MTUM"].where(R["MTUM"].notna(), R["SPY"])
    # bitcoin weight in the gold/bitcoin leg: regression of RSSX over the period in which it exists
    d = pd.concat([R["RSSX"] - R["SPY"], R["GLD"] - rf, btc - rf], axis=1).dropna()
    b, *_ = np.linalg.lstsq(d.iloc[:, 1:].to_numpy(), d.iloc[:, 0].to_numpy(), rcond=None)
    wb = float(np.clip(b[1] / (b[0] + b[1]), 0.0, 0.5))
    L["GLDBTC"] = (wb * btc + (1 - wb) * R["GLD"]).where(btc.notna(), R["GLD"])
    return L, rf, wb


def model_returns(etf: str) -> pd.Series:
    L, rf, _ = legs()
    w = STACK[etf]
    return sum(k * L[c] for c, k in w.items()) - (sum(w.values()) - 1) * rf


@lru_cache(maxsize=None)
def calibration() -> pd.DataFrame:
    C, _, _ = load_panels(list(STACK))
    rows = []
    for t in STACK:
        real = C[t].loc[REAL_FROM.get(t):].pct_change().dropna()
        m = model_returns(t).reindex(real.index)
        ok = m.notna()
        real, m = real[ok], m[ok]
        ann = lambda r: (1 + r).prod() ** (252 / len(r)) - 1   # noqa: E731
        rows.append({"ETF": t, "model": DESC[t], "real ETF since": real.index[0].date(), "days": len(real),
                     "real CAGR": ann(real), "model CAGR": ann(m), "observed drag p.a.": float((m - real).mean() * 252),
                     "real vol": float(real.std() * np.sqrt(252)), "model vol": float(m.std() * np.sqrt(252)),
                     "daily correlation": float(real.corr(m)),
                     "tracking error p.a.": float((real - m).std() * np.sqrt(252))})
    return pd.DataFrame(rows).set_index("ETF")


@lru_cache(maxsize=None)
def stack_panels(need: tuple, mode: str = "structural"):
    """(close, open, first) with the STACK ETFs extended backwards by the model. mode: structural | calibrated."""
    need = set(need)
    others = sorted(need - set(STACK))
    Cf, Of, _ = load_panels(sorted(need | {"SPY", "QQQ", "BIL"}))
    Cf, Of = Cf.copy(), Of.copy()
    cal = calibration()
    for t in sorted(need & set(STACK)):
        if t in REAL_FROM:
            Cf.loc[Cf.index < REAL_FROM[t], t] = np.nan
            Of.loc[Of.index < REAL_FROM[t], t] = np.nan
        k = cal.loc[t, "observed drag p.a."] / 252 if mode == "calibrated" else 0.0
        r = (model_returns(t).reindex(Cf.index) - k).to_numpy()
        vals = Cf[t].to_numpy().copy()
        i = int(np.argmax(np.isfinite(vals)))
        while i > 0 and np.isfinite(r[i]):
            vals[i - 1] = vals[i] / (1 + r[i])
            i -= 1
        c = pd.Series(vals, index=Cf.index)
        Of[t] = Of[t].where(Of[t].notna(), c.shift(1))          # in the modelled stretch, open = previous close
        Cf[t] = c
    first = Cf[others + sorted(need & set(STACK))].notna().all(axis=1).idxmax()
    return Cf, Of, first


def exposure(core: dict) -> dict:
    e: dict = {}
    for t, w in core.items():
        for c, k in STACK[t].items():
            e[KIND[c]] = e.get(KIND[c], 0.0) + w * k
    e["total"] = sum(e.values())
    return e


# ---------------------------------------------------------------- calib
def cmd_calib(a):
    cal = calibration().reset_index()
    cal.to_csv(OUT / "calibration.csv", index=False)
    print(cal.round(3).to_string(index=False))
    print("bitcoin weight in the RSSX gold/bitcoin leg:", round(legs()[2], 3))
    ex = pd.DataFrame({n: exposure(c) for n, c in CORES.items()}).T.fillna(0.0)
    ex.index.name = "core"
    ex.reset_index().to_csv(OUT / "exposure.csv", index=False)
    print(ex.round(2).to_string())
    # the whole core: model × real, over the period in which all of its ETFs exist
    Cr, _, _ = load_panels(list(STACK) + ["QQQ", "SPY", "VOO"])
    rf = risk_free(Cr.index)
    rows = []
    for n, core in CORES.items():
        t0 = max(pd.Timestamp(REAL_FROM.get(t, Cr[t].first_valid_index())) for t in core)
        t0 = max(t0, max(Cr[t].first_valid_index() for t in core))
        w = pd.Series(core)
        for lab, R in (("real ETFs", Cr[list(core)].loc[t0:].pct_change().iloc[1:]),
                       ("model", pd.DataFrame({t: model_returns(t) for t in core}).loc[t0:].iloc[1:])):
            g = (1 + R).cumprod()
            eq = (g * w).sum(axis=1)                              # buy & hold, no internal rebalancing
            eq = pd.concat([pd.Series([1.0], index=[t0]), eq])
            s = pf.curve_stats(eq, rf)
            rows.append({"core": n, "series": lab, "since": t0.date(), "CAGR": s["cagr"], "vol": s["vol"],
                         "Sharpe − rf": s["sharpe"], "Max DD": s["max_dd"]})
        for b in ("SPY", "QQQ"):
            s = pf.curve_stats(Cr[b].loc[t0:], rf)
            rows.append({"core": n, "series": f"B&H {b}", "since": t0.date(), "CAGR": s["cagr"], "vol": s["vol"],
                         "Sharpe − rf": s["sharpe"], "Max DD": s["max_dd"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "real_vs_model.csv", index=False)
    print(df.round(3).to_string(index=False))
    # long history of the core alone (structural and calibrated model) × SPY, QQQ and 70/20/10
    st = common_start()
    rows = []
    for mode in ("structural", "calibrated"):
        for n, core in CORES.items():
            Cf, Of, first = stack_panels(tuple(sorted(set(core) | {"QQQ", "SPY"})), mode)
            W0 = pd.DataFrame({"SPY": 0.0}, index=Cf.index)
            r = pf.simulate_core_sleeve(W0, Of, Cf, core, sleeve=0.0, start=max(st, first))
            g, nn = r.stats("gross", rf), r.stats("net", rf)
            rows.append({"model": mode, "core": n, "since": max(st, first).date(), "CAGR": g["cagr"],
                         "CAGR after tax (liq.)": nn["cagr_liq"], "vol": g["vol"], "Sharpe − rf": g["sharpe"],
                         "Max DD": g["max_dd"], "worst year": g["worst_year"], "recovery (days)": g["recovery_days"]})
    Cv, Ov, f2 = load_panels(["VOO", "BND", "GLD", "SPY", "QQQ"])
    W0 = pd.DataFrame({"SPY": 0.0}, index=Cv.index)
    for n, core in (("70/20/10 VOO/BND/GLD (report)", {"VOO": 0.7, "BND": 0.2, "GLD": 0.1}), ("100% SPY", {"SPY": 1.0}),
                    ("100% QQQ", {"QQQ": 1.0})):
        r = pf.simulate_core_sleeve(W0, Ov, Cv, core, sleeve=0.0, start=max(st, f2))
        g, nn = r.stats("gross", rf), r.stats("net", rf)
        rows.append({"model": "—", "core": n, "since": max(st, f2).date(), "CAGR": g["cagr"],
                     "CAGR after tax (liq.)": nn["cagr_liq"], "vol": g["vol"], "Sharpe − rf": g["sharpe"],
                     "Max DD": g["max_dd"], "worst year": g["worst_year"], "recovery (days)": g["recovery_days"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "core_alone.csv", index=False)
    print(df.round(3).to_string(index=False))


# ---------------------------------------------------------------- port
def cmd_port(a):
    st = common_start()
    grids, risks, mcs = [], [], []
    for mode in ("structural", "calibrated"):
        jobs = [(cn, c, k, st, a.paths, True, mode) for cn, c in CORES.items() for k in PORT_KEYS]
        with ProcessPoolExecutor(a.jobs) as ex:
            res = list(ex.map(_port_job, jobs))
        grid = pd.DataFrame([r for x in res for r in x[0]])
        base = grid[grid.sleeve == 0].set_index(["core", "key"])
        for c in ("CAGR after tax (liq.)", "Sharpe after tax − rf", "Max DD after tax"):
            grid[f"Δ {c}"] = [v - base.loc[(cn, k), c] for cn, k, v in zip(grid.core, grid.key, grid[c])]
        grids.append(grid.assign(model=mode))
        risks.append(pd.DataFrame([r for x in res for r in x[1]]).assign(model=mode))
        mcs.append(pd.concat([m for x in res for m in x[2]]).assign(model=mode))
        if mode == "structural":
            for x in res:
                if x[5] == MAIN and x[6] in ("blend", "blend3x_a", "blend3x_c", "tqqq_ftlt"):
                    x[4].to_csv(OUT / f"equity_{x[6]}.csv")
    pd.concat(grids).to_csv(OUT / "portfolio.csv", index=False)
    pd.concat(risks).to_csv(OUT / "portfolio_risk.csv", index=False)
    pd.concat(mcs).to_csv(OUT / "portfolio_mc.csv", index=False)
    g = grids[0]
    show = g[(g.core == MAIN) & g["rebalancing"].isin(["—", "annual"]) & (g.sleeve < 1)]
    print(show[["strategy", "sleeve", "CAGR after tax (liq.)", "Sharpe after tax − rf", "Max DD after tax", "worst year after tax"]]
          .round(3).to_string(index=False))


# ---------------------------------------------------------------- contributions
def _contrib_job(args):
    cn, core, key, st = args
    p = P(key)
    Cf, Of, first = stack_panels(tuple(sorted(set(p.W.columns) | set(core) | {"QQQ"})), "structural")
    C, O = Cf.loc[first:], Of.loc[first:]
    st = max(pd.Timestamp(st), first)
    rf = risk_free(C.index)
    rows = []
    pols = [("fixed contribution in proportion, never sells", "never", "split"),
            ("contribution to the side below target, never sells", "never", "target"),
            ("fixed contribution + annual rebalancing (sells)", "annual", "split"),
            ("contribution to the side below target + annual rebalancing", "annual", "target")]
    for f in (0.0,) + SLEEVES:
        for lab, pol, cm in (pols if f > 0 else pols[:1]):
            r = pf.simulate_core_sleeve(p.W, O, C, core, sleeve=f, policy=pol, start=st, initial=1000.0, contrib=1000.0,
                                        contrib_mode=cm, with_gross=False)
            n = r.stats("net", rf)
            sh = r.net.sleeve / r.net.equity
            rows.append({"core": cn, "key": key, "strategy": SHORT[key], "sleeve": f, "rule": lab if f > 0 else "—",
                         "IRR after tax (liq.)": n["irr_liq"], "final wealth per US$ 1 contributed": n["final_liq"] / n["contributed"],
                         "unit Max DD after tax": n["max_dd"], "unit Sharpe − rf": n["sharpe"],
                         "final sleeve": float(sh.iloc[-1]), "max sleeve (after year 1)": float(sh.iloc[252:].max()),
                         "mean sleeve": float(sh.iloc[252:].mean()), "tax paid / total contributed": n["tax_paid"] / n["contributed"],
                         "rebalances by sale": r.net.rebalances})
    return rows


def cmd_contrib(a):
    st = common_start()
    jobs = [(cn, c, k, st) for cn, c in CORES.items() for k in AP_KEYS]
    with ProcessPoolExecutor(a.jobs) as ex:
        rows = [r for rr in ex.map(_contrib_job, jobs) for r in rr]
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "contributions.csv", index=False)
    print(df[df.core == MAIN].drop(columns=["core", "key"]).round(3).to_string(index=False))


# ---------------------------------------------------------------- html
def cmd_html(a):
    F2 = ("Sharpe − rf", "Sharpe after tax − rf", "Sortino after tax", "daily correlation", "beta vs the core", "correlation",
          "correlation on the core's down days", "correlation on the worst 5% of days", "unit Sharpe − rf",
          "final wealth per US$ 1 contributed", "equities", "gold", "trend", "carry", "gold/bitcoin", "total")
    RAW = ("real ETF since", "days", "since", "recovery (days)", "blocks (days)", "rebalances by sale")
    parts = []
    rec = OUT / "reading.html"
    if rec.exists():
        parts.append("<h2>Reading</h2>" + rec.read_text(encoding="utf-8"))
    parts.append("<h2>1. The core's ETFs: model × real</h2><p class='sub'>Before launch, each ETF is rebuilt "
                 "from its components. “Observed drag” is how much less the real ETF returned than the model per year; the "
                 "“structural” model ignores this drag and the “calibrated” one deducts it over the whole history.</p>" +
                 _tbl(pd.read_csv(OUT / "calibration.csv"), f2=F2, raw=RAW) +
                 "<h3>Exposure of each core (per US$ 1 invested)</h3>" + _tbl(pd.read_csv(OUT / "exposure.csv"), f2=F2) +
                 "<h3>The whole core over the period in which all ETFs exist</h3>" +
                 _tbl(pd.read_csv(OUT / "real_vs_model.csv"), f2=F2, raw=RAW) +
                 "<h3>The core alone over the long history (modelled before the launches)</h3>" +
                 _tbl(pd.read_csv(OUT / "core_alone.csv"), f2=F2, raw=RAW))
    g = pd.read_csv(OUT / "portfolio.csv")
    rk = pd.read_csv(OUT / "portfolio_risk.csv")
    mc = pd.read_csv(OUT / "portfolio_mc.csv")
    cols = ["strategy", "sleeve", "CAGR", "CAGR after tax (liq.)", "Sharpe after tax − rf", "Sortino after tax", "Max DD after tax",
            "worst year after tax", "recovery (days)", "max sleeve", "Δ CAGR after tax (liq.)", "Δ Sharpe after tax − rf",
            "Δ Max DD after tax"]
    for mode in ("structural", "calibrated"):
        parts.append(f"<h2>2. Total portfolio, {mode} model (annual rebalancing, after tax)</h2>")
        for cn in CORES:
            m = g[(g.model == mode) & (g.core == cn)]
            b = m[m.sleeve == 0].iloc[[0]].assign(strategy="core without the sleeve")
            body = (_tbl(pd.concat([b, m[(m["rebalancing"] == "annual")]])[cols], f2=F2, raw=RAW) +
                    "<h3>Rebalancing rule (20% sleeve)</h3>" +
                    _tbl(m[(m.sleeve == 0.2)][["strategy", "rebalancing", "CAGR after tax (liq.)", "Sharpe after tax − rf",
                                               "Max DD after tax", "max sleeve", "final sleeve"]], f2=F2) +
                    "<h3>Correlation and risk share</h3>" +
                    _tbl(rk[(rk.model == mode) & (rk.core == cn)].drop(columns=["core", "key", "model"]), f2=F2) +
                    "<h3>10-year Monte Carlo (annual rebalancing, 20-day blocks)</h3>" +
                    _tbl(mc[(mc.model == mode) & (mc.core == cn) & (mc["rebalancing"] == "annual") &
                            (mc["blocks (days)"] == 20)].drop(columns=["core", "key", "model", "rebalancing",
                                                                      "blocks (days)"]), f2=F2))
            op = " open" if (mode == "structural" and cn == MAIN) else ""
            parts.append(f"<details{op}><summary><b>{_h.escape(cn)}</b></summary>{body}</details>")
    ap = OUT / "contributions.csv"
    if ap.exists():
        d = pd.read_csv(ap)
        parts.append("<h2>3. Allocation by monthly contributions</h2><p class='sub'>Starting from zero, US$ 1,000 per month from "
                     "Feb/2011 to Nov/2026, structural model. “IRR” is the investor's annual return on the contributions, after tax, "
                     "liquidating at the end. The max drawdown is that of the unit (without the effect of the contributions).</p>")
        for cn in CORES:
            op = " open" if cn == MAIN else ""
            parts.append(f"<details{op}><summary><b>{_h.escape(cn)}</b></summary>" +
                         _tbl(d[d.core == cn].drop(columns=["core", "key"]), f2=F2, raw=RAW) + "</details>")
    parts.append("<h2>How to reproduce</h2><pre>" + _h.escape(__doc__.split("\n\n")[1]) + "</pre>")
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Return stacked core + tactical sleeve</title>
<style>{CSS}</style></head><body>
<h1>Total portfolio with your core: return stacked ETFs and factors + tactical sleeve</h1>
<p class="sub">15% tax on the net profit realized in the year, no loss offsetting; sleeve execution: signal at the
close, order at the next open; 5 bps. “(liq.)” = liquidating everything on the last day.</p>
<div class="box"><b>Read before the numbers.</b> GDE, RSST, RSSY and RSSX are 1.5 to 4.5 years old. Almost all of the
history below is a <b>model</b> of these funds built from the components (S&amp;P 500, gold, managed futures funds,
bitcoin). The model gets the equity and gold parts right and the trend and carry parts wrong, which depend on each
manager's implementation. All the caveats of the main report about the sleeve strategies also apply.</div>
{''.join(parts)}
</body></html>"""
    Path("output/portfolio/core/core_portfolio.html").write_text(doc, encoding="utf-8")
    print("Report:", Path("output/portfolio/core/core_portfolio.html").resolve())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["calib", "port", "contrib", "html"])
    ap.add_argument("--jobs", type=int, default=12)
    ap.add_argument("--paths", type=int, default=2000)
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    {"calib": cmd_calib, "port": cmd_port, "contrib": cmd_contrib, "html": cmd_html}[a.cmd](a)


if __name__ == "__main__":
    main()
