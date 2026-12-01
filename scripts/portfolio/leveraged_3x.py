"""Variants with 3x ETFs and evaluation at the total-portfolio level (long-term core + tactical sleeve).

    python -m scripts.robust.robustness --only fdn_xlu yypt tqqq_ftlt xlu_jnk blend3x_a blend3x_b blend3x_c blend_lev blend \
           --out output/portfolio/leveraged_3x          # robustness battery for each variant (20-day blocks)
    python -m scripts.robust.synth_blocks fdn_xlu yypt tqqq_ftlt xlu_jnk blend3x_a blend3x_b blend3x_c blend_lev blend \
           --out output/portfolio/leveraged_3x          # synthetic markets with 120-day blocks
    python -m scripts.portfolio.leveraged_3x modes            # three execution modes (2016 →)
    python -m scripts.portfolio.leveraged_3x ext              # simulated history since 2007 (synthetic 3x ETFs before they existed)
    python -m scripts.portfolio.leveraged_3x shares           # whole shares, IBKR minimum commission, QQQM/SPYM
    python -m scripts.portfolio.leveraged_3x port             # total portfolio: sleeve 0/10/20/30%, rebalancing, risk, Monte Carlo
    python -m scripts.portfolio.leveraged_3x portmodes        # execution modes at the portfolio level (after `modes`)
    python -m scripts.portfolio.leveraged_3x html             # figures + output/portfolio/leveraged_3x/leveraged_3x.html

The long-term core is a parameter (CORES). The first one is used in the recommendation; to test
yours, change the weights in CORES or pass --core "VOO=0.6,BND=0.3,GLD=0.1".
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
from tbt import robust as rb
from tbt.ohlc import load_panels, real_panels, risk_free
from tbt.sim import IBKR_FIXED, IBKR_TIERED, simulate
from scripts.robust.robustness import SPECS, VARIANTS_3X, Spec, prepare

OUT = Path("output/portfolio/leveraged_3x")
FIG = Path("reports/figures")
KEYS = VARIANTS_3X + ["blend"]          # "blend" (Blend 4, no 3x) is the reference
SHORT = {"fdn_xlu": "FDN vs XLU", "yypt": "YYPT TQQQ FTLT", "tqqq_ftlt": "TQQQ FTLT", "xlu_jnk": "XLU and JNK (control)",
         "blend3x_a": "Blend 3x A", "blend3x_b": "Blend 3x B", "blend3x_c": "Blend 3x C",
         "blend_lev": "Leveraged Blend 4", "blend": "Blend 4 (no 3x)"}
CORES = {"70/20/10 VOO/BND/GLD": {"VOO": 0.70, "BND": 0.20, "GLD": 0.10},
         "100% VOO": {"VOO": 1.0},
         "60/40 VOO/BND": {"VOO": 0.60, "BND": 0.40}}
MAIN_CORE = next(iter(CORES))
SLEEVES = (0.10, 0.20, 0.30)
POLICIES = {"never": "never", "annual": "annual", "band": "band ±5 p.p."}
CAPS = (1_000, 10_000, 25_000, 50_000)
LEV = {"TQQQ": ("QQQ", 3), "UPRO": ("SPY", 3), "SQQQ": ("QQQ", -3), "QLD": ("QQQ", 2), "SSO": ("SPY", 2)}

# Reference sleeves in the total portfolio: simply hold the ETF, no rule at all.
REFS = {"bh_qqq": "QQQ", "bh_qld": "QLD", "bh_tqqq": "TQQQ"}
SHORT.update({"bh_qqq": "Hold only QQQ (ref.)", "bh_qld": "Hold only QLD 2x (ref.)", "bh_tqqq": "Hold only TQQQ 3x (ref.)"})
PORT_KEYS = KEYS + list(REFS)


@lru_cache(maxsize=None)
def P(key):
    if key in REFS:
        from types import SimpleNamespace

        t = REFS[key]
        Cf, Of, first = load_panels([t, "QQQ", "SPY"])
        C, O = Cf.loc[first:], Of.loc[first:]
        return SimpleNamespace(key=key, name=SHORT[key], C=C, O=O, W=pd.DataFrame({t: 1.0}, index=C.index),
                               start=C.index[0])
    return prepare(key)


def common_start(keys=KEYS) -> pd.Timestamp:
    return max(P(k).start for k in keys)


# ---------------------------------------------------------------- 1. execution modes
def _modes_job(key):
    from scripts.robust.near_close import START, three_modes

    r = three_modes(key, START)
    eq = r["ideal"].gross.equity
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    rf = risk_free(eq.index)
    rows = []
    for m, lab in (("ideal", "close ideal (Composer)"), ("moc", "15:45 signal → MOC"), ("open", "close → open")):
        g, n = r[m].stats("gross", rf), r[m].stats("net", rf)
        rows.append({"key": key, "strategy": SHORT[key], "mode": lab, "CAGR": g["cagr"], "CAGR after tax (liq.)": n["cagr_liq"],
                     "Sharpe − rf": g["sharpe_rf"], "Sharpe after tax − rf": n["sharpe_rf"], "Max DD": g["max_dd"],
                     "Max DD after tax": n["max_dd"], "turns/year": g["rotations_yr"], "orders/year": g["orders_yr"],
                     "days with a different signal": float(r["diff"].mean()) if m == "moc" else np.nan,
                     "different signal (days/year)": float(r["diff"].sum() / yrs) if m == "moc" else np.nan})
    return rows


def cmd_modes(a):
    from scripts.robust.near_close import START, w1545_symphony

    sids = list(dict.fromkeys(s for k in KEYS for s in SPECS[k]["ids"]))
    with ProcessPoolExecutor(min(a.jobs, len(sids))) as ex:
        list(ex.map(w1545_symphony, sids))
    with ProcessPoolExecutor(min(a.jobs, len(KEYS))) as ex:
        rows = [r for rr in ex.map(_modes_job, KEYS) for r in rr]
    p = P("blend")
    rf = risk_free(p.C.index)
    bh = simulate(pd.DataFrame({"QQQ": 1.0}, index=p.C.index), p.O, p.C, exec="close", cost_bps=0, start=START)
    g, n = bh.stats("gross", rf), bh.stats("net", rf)
    rows.append({"key": "bh_qqq", "strategy": "B&H QQQ", "mode": "buy & hold", "CAGR": g["cagr"],
                 "CAGR after tax (liq.)": n["cagr_liq"], "Sharpe − rf": g["sharpe_rf"], "Sharpe after tax − rf": n["sharpe_rf"],
                 "Max DD": g["max_dd"], "Max DD after tax": n["max_dd"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "modes.csv", index=False)
    print(df.drop(columns=["key"]).round(3).to_string(index=False))


# ---------------------------------------------------------------- 2. simulated history (before the 3x ETFs existed)
def extended_panels(tickers) -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp, pd.DataFrame]:
    """Panels with the leveraged ETFs extended backwards: daily return = L × index − (L−1) × interest −
    drag, with the drag calibrated over the period in which the ETF exists. Also returns the calibration."""
    Cf, Of, _ = load_panels(set(tickers) | {"QQQ", "SPY", "BIL"})
    Cf, Of = Cf.copy(), Of.copy()
    rf = risk_free(Cf.index)
    cal = []
    for t, (u, L) in LEV.items():
        if t not in Cf:
            continue
        real = Cf[t].dropna()
        t0 = real.index[0]
        ru = Cf[u].pct_change()
        gap = Of[u] / Cf[u].shift(1) - 1
        model = L * ru - (L - 1) * rf
        rr = Cf[t].pct_change()
        ov = rr.dropna().index
        k = float((model.loc[ov] - rr.loc[ov]).mean())            # daily drag (fee + swap + error)
        sim_ov = (1 + model.loc[ov] - k).prod() ** (252 / len(ov)) - 1
        real_ov = (1 + rr.loc[ov]).prod() ** (252 / len(ov)) - 1
        cal.append({"ETF": t, "index": u, "L": L, "exists since": t0.date(), "calibrated drag p.a.": k * 252,
                    "real CAGR in overlap": real_ov, "model CAGR in overlap": sim_ov,
                    "daily correlation": float(model.loc[ov].corr(rr.loc[ov]))})
        rs = (model - k)
        pre = Cf.index[(Cf.index < t0) & ru.notna().to_numpy()]
        if not len(pre):
            continue
        c = pd.Series(np.nan, index=Cf.index)
        c.loc[t0] = real.loc[t0]
        ix = Cf.index.get_indexer(pre)
        vals = c.to_numpy().copy()
        i0 = Cf.index.get_loc(t0)
        rsv = rs.to_numpy()
        for i in range(i0, ix[0], -1):
            vals[i - 1] = vals[i] / (1 + rsv[i])
        c = pd.Series(vals, index=Cf.index)
        o = c.shift(1) * (1 + L * gap)
        Cf[t] = Cf[t].where(Cf[t].notna(), c)
        Of[t] = Of[t].where(Of[t].notna(), o)
        Of[t] = Of[t].where(Of[t].notna() | Cf[t].isna(), Cf[t])
    first = Cf[sorted(set(tickers) | {"QQQ", "SPY"})].notna().all(axis=1).idxmax()
    return Cf, Of, first, pd.DataFrame(cal)


def _ext_job(key):
    sd = SPECS[key]
    spec = Spec(sd["ids"], remap=sd.get("remap"))
    core = {"SPY": 0.70, "BND": 0.20, "GLD": 0.10}                 # VOO only exists since 2010: SPY instead
    Cf, Of, first, cal = extended_panels(spec.tickers() | set(core))
    W = spec(Cf).loc[first:]
    C, O = Cf.loc[first:], Of.loc[first:]
    start = C.index[60]
    real_start = P(key).start
    rf = risk_free(C.index)
    Wq = pd.DataFrame({"QQQ": 1.0}, index=C.index)
    rows, curves = [], {}
    for lab, a, b in (("Simulated + real", start, None), ("Simulated stretch only", start, real_start),
                      ("2008 crisis (Oct/07–Mar/09)", "2007-10-09", "2009-03-09")):
        a = max(pd.Timestamp(a), start)
        if b is not None and pd.Timestamp(b) <= a:
            continue
        for nm, w, ex, cost in ((SHORT[key], W, "next_open", 5), ("B&H QQQ", Wq, "close", 0)):
            s = simulate(w, O, C, start=a, end=b, exec=ex, cost_bps=cost)
            g, n = s.stats("gross", rf), s.stats("net", rf)
            rows.append({"key": key, "period": lab, "strategy": nm, "from": a.date(),
                         "to": (pd.Timestamp(b) if b is not None else C.index[-1]).date(),
                         "CAGR": g["cagr"], "CAGR after tax (liq.)": n["cagr_liq"], "total return": g["total_return"],
                         "Sharpe − rf": g["sharpe_rf"], "Max DD": g["max_dd"], "worst year after tax": n["worst_year"]})
            if lab == "Simulated + real":
                curves[nm] = s.net.equity
    # total portfolio over the stretch that includes 2008 (core with SPY instead of VOO)
    prow = []
    b0 = pf.simulate_core_sleeve(W, O, C, core, sleeve=0.0, start=start)
    n0 = b0.stats("net", rf)
    prow.append({"key": key, "strategy": SHORT[key], "sleeve": 0.0, "from": start.date(), "CAGR after tax (liq.)": n0["cagr_liq"],
                 "Sharpe after tax − rf": n0["sharpe"], "Max DD": n0["max_dd"], "worst year": n0["worst_year"],
                 "DD in 2008": float((b0.net.equity.loc["2007-10-09":"2009-03-09"] /
                                      b0.net.equity.loc["2007-10-09":"2009-03-09"].cummax() - 1).min())})
    for f in SLEEVES:
        r = pf.simulate_core_sleeve(W, O, C, core, sleeve=f, policy="annual", start=start)
        n = r.stats("net", rf)
        e = r.net.equity.loc["2007-10-09":"2009-03-09"]
        prow.append({"key": key, "strategy": SHORT[key], "sleeve": f, "from": start.date(), "CAGR after tax (liq.)": n["cagr_liq"],
                     "Sharpe after tax − rf": n["sharpe"], "Max DD": n["max_dd"], "worst year": n["worst_year"],
                     "DD in 2008": float((e / e.cummax() - 1).min()) if len(e) > 5 else np.nan})
    eq = pd.DataFrame(curves)
    eq.columns = [key, "QQQ"]
    return rows, prow, cal, eq


def cmd_ext(a):
    with ProcessPoolExecutor(min(a.jobs, len(KEYS))) as ex:
        res = list(ex.map(_ext_job, KEYS))
    df = pd.DataFrame([r for x in res for r in x[0]])
    dp = pd.DataFrame([r for x in res for r in x[1]])
    cal = pd.concat([x[2] for x in res]).drop_duplicates("ETF")
    df.to_csv(OUT / "ext.csv", index=False)
    dp.to_csv(OUT / "ext_portfolio.csv", index=False)
    cal.to_csv(OUT / "ext_calibration.csv", index=False)
    eq = pd.concat([x[3][[k]] for x, k in zip(res, KEYS)] + [res[0][3][["QQQ"]]], axis=1)
    eq.to_csv(OUT / "ext_equity.csv")
    print(cal.round(4).to_string(index=False))
    print(df.drop(columns=["key"]).round(3).to_string(index=False))
    print(dp.drop(columns=["key"]).round(3).to_string(index=False))


# ---------------------------------------------------------------- 3. whole shares and minimum commission
def _shares_job(key):
    p = P(key)
    tk = sorted(c for c in p.W.columns if (p.W[c] != 0).any())
    swap = {a: b for a, b in (("QQQ", "QQQM"), ("SPY", "SPYM")) if a in tk}
    Cr, Or, Dv, Lt = real_panels(tk + sorted(swap.values()), p.C.index)
    rows = []
    coms = (("no minimum (5 bps only)", None), ("IBKR tiered (min. US$ 0.35)", IBKR_TIERED),
            ("IBKR fixed (min. US$ 1.00)", IBKR_FIXED))
    blocks = [("full history", p.start, None)]
    if swap:
        blocks += [("2021 → today", pd.Timestamp("2021-01-04"), None), ("2021 → today, QQQM/SPYM", pd.Timestamp("2021-01-04"), swap)]
    for lab, st, tmap in blocks:
        kw = dict(start=st, exec="next_open", div=Dv, cost_bps=5, trade_map=tmap)
        ref = simulate(p.W, Or, Cr, initial=1e7, **kw)
        ref_c = ref.stats("net")["cagr_liq"]
        yrs = (Cr.index[-1] - st).days / 365.25
        price = {t: float(Cr[t].loc[st:].iloc[0] * Lt[t].loc[st:].iloc[0]) for t in (tk if not tmap else sorted(set(tk) - set(tmap) | set(tmap.values())))}
        for cap in CAPS:
            for cn, com in coms:
                s = simulate(p.W, Or, Cr, initial=cap, lots=Lt, commission=com, **kw)
                n = s.stats("net")
                cw = s.net.weights["CASH"]
                rows.append({"key": key, "strategy": SHORT[key], "window": lab, "initial capital": cap, "commission": cn,
                             "CAGR after tax (liq.)": n["cagr_liq"], "fractional (ref.)": ref_c,
                             "cost p.p./year": (ref_c - n["cagr_liq"]) * 100, "mean cash": float(cw.mean()),
                             "commissions/year (US$)": s.net.commissions / yrs, "orders/year": n["orders_yr"],
                             "Max DD after tax": n["max_dd"], "priciest share at start (US$)": max(price.values())})
    return rows


def cmd_shares(a):
    with ProcessPoolExecutor(min(a.jobs, len(KEYS))) as ex:
        rows = [r for rr in ex.map(_shares_job, KEYS) for r in rr]
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "whole_shares.csv", index=False)
    piv = df[df.window == "full history"].pivot_table(index=["strategy", "commission"], columns="initial capital",
                                                           values="cost p.p./year", sort=False)
    print(piv.round(2).to_string())


# ---------------------------------------------------------------- 4. total portfolio
def _row(r, rf, **kw):
    n, g = r.stats("net", rf), r.stats("gross", rf)
    return {**kw, "CAGR": g["cagr"], "CAGR after tax (liq.)": n["cagr_liq"], "Sharpe − rf": g["sharpe"],
            "Sharpe after tax − rf": n["sharpe"], "Sortino after tax": n["sortino"], "vol": n["vol"], "Max DD": g["max_dd"],
            "Max DD after tax": n["max_dd"], "worst year after tax": n["worst_year"], "Ulcer": n["ulcer"],
            "recovery (days)": n["recovery_days"], "final sleeve": n["sleeve_final"], "max sleeve": n["sleeve_max"],
            "rebalances/year": n["rebalances_yr"], "orders/year": n["orders_yr"], "tax paid (US$ per 100k)": n["tax_paid"]}


def _port_job(args):
    core_name, core, key, start, n_paths, with_mc, *rest = args
    p = P(key)
    need = set(p.W.columns) | set(core) | {"QQQ"}
    if rest and rest[0]:           # new core ETFs extended backwards (scripts/portfolio/core_portfolio.py)
        from scripts.portfolio.core_portfolio import stack_panels

        Cf, Of, first = stack_panels(tuple(sorted(need)), rest[0])
    else:
        Cf, Of, first = load_panels(need)
    C, O = Cf.loc[first:], Of.loc[first:]
    st = max(pd.Timestamp(start), first)
    rf = risk_free(C.index)
    kw = dict(core=core_name, key=key, strategy=SHORT[key])
    base = pf.simulate_core_sleeve(p.W, O, C, core, sleeve=0.0, start=st)
    solo = pf.simulate_core_sleeve(p.W, O, C, core, sleeve=1.0, start=st)
    grid = [_row(base, rf, **kw, sleeve=0.0, rebalancing="—"), _row(solo, rf, **kw, sleeve=1.0, rebalancing="—")]
    curves = {"core": base.net.equity, "strategy": solo.net.equity}
    for f in SLEEVES:
        for pol, lab in POLICIES.items():
            r = pf.simulate_core_sleeve(p.W, O, C, core, sleeve=f, policy=pol, start=st)
            grid.append(_row(r, rf, **kw, sleeve=f, rebalancing=lab))
            if pol == "annual":
                curves[f"sleeve {f:.0%}"] = r.net.equity
    r_core, r_s = base.gross.equity.pct_change().iloc[1:], solo.net.equity.pct_change().iloc[1:]
    risk = []
    for f in SLEEVES:
        x = pf.risk_split(r_core, r_s, f)
        risk.append({**kw, "sleeve": f, "correlation": x["corr"], "correlation on the core's down days": x["corr_down"],
                     "correlation on the worst 5% of days": x["corr_worst5"], "beta vs the core": x["beta"],
                     "risk share": x["risk_share"], "portfolio vol": x["vol"],
                     "strategy vol": float(r_s.std() * np.sqrt(252)), "core vol": float(r_core.std() * np.sqrt(252))})
    mc, dist = [], None
    if with_mc:
        # Besides the history as it was, two stress scenarios: the strategy loses half of its mean
        # return, or loses all of its edge (same mean daily return as the core, with its own volatility).
        j = pd.concat([r_core, r_s], axis=1).dropna()
        scen = {"historical": r_s, "half of sleeve return": r_s - 0.5 * j.iloc[:, 1].mean(),
                "sleeve with no edge": r_s - j.iloc[:, 1].mean() + j.iloc[:, 0].mean()}
        runs = [(pol, lab, blk, "historical") for pol, lab in POLICIES.items() for blk in (20, 120)
                if blk == 20 or pol == "annual"]
        runs += [("annual", POLICIES["annual"], 20, sc) for sc in list(scen)[1:]]
        for pol, lab, blk, sc in runs:
            if True:
                d = pf.joint_bootstrap(r_core, scen[sc], fractions=(0.0,) + SLEEVES, policy=pol, n_paths=n_paths,
                                       mean_block=blk, seed=3)
                sm = pf.summarize_joint(d).reset_index().rename(columns={"f": "sleeve"})
                sm.insert(0, "scenario", sc)
                sm.insert(0, "blocks (days)", blk)
                sm.insert(0, "rebalancing", lab)
                for k_, v in kw.items():
                    sm.insert(0, k_, v)
                mc.append(sm)
                if pol == "annual" and blk == 20 and sc == "historical":
                    dist = d.assign(key=key)
    return grid, risk, mc, dist, pd.DataFrame(curves), core_name, key


def parse_core(txt: str) -> dict:
    return {k.strip().upper(): float(v) for k, v in (x.split("=") for x in txt.split(","))}


def cmd_port(a):
    cores = dict(CORES)
    if a.core:
        cores = {a.core: parse_core(a.core), **cores}
    main_core = next(iter(cores))
    st = common_start()
    jobs = [(cn, c, k, st, a.paths, True) for cn, c in cores.items() for k in PORT_KEYS]
    with ProcessPoolExecutor(a.jobs) as ex:
        res = list(ex.map(_port_job, jobs))
    grid = pd.DataFrame([r for x in res for r in x[0]])
    base = grid[grid.sleeve == 0].set_index(["core", "key"])
    for c in ("CAGR after tax (liq.)", "Sharpe after tax − rf", "Max DD after tax"):
        grid[f"Δ {c}"] = [v - base.loc[(cn, k), c] for cn, k, v in zip(grid.core, grid.key, grid[c])]
    grid.to_csv(OUT / "portfolio.csv", index=False)
    pd.DataFrame([r for x in res for r in x[1]]).to_csv(OUT / "portfolio_risk.csv", index=False)
    pd.concat([m for x in res for m in x[2]]).to_csv(OUT / "portfolio_mc.csv", index=False)
    pd.concat([x[3] for x in res if x[5] == main_core]).to_csv(OUT / "portfolio_mc_dist.csv", index=False)
    for x in res:
        if x[5] == main_core:
            x[4].to_csv(OUT / f"portfolio_{x[6]}_equity.csv")
    (OUT / "core.txt").write_text(main_core + "\n" + str(st.date()), encoding="utf-8")
    show = grid[(grid.core == main_core) & (grid["rebalancing"].isin(["—", "annual"]))]
    print("core:", main_core, "· since", st.date())
    print(show[["strategy", "sleeve", "CAGR after tax (liq.)", "Sharpe after tax − rf", "Max DD after tax", "worst year after tax",
                "Δ CAGR after tax (liq.)", "Δ Sharpe after tax − rf"]].round(3).to_string(index=False))


def cmd_portmodes(a):
    """Execution modes at the portfolio level (2016 →), 20% and 100% sleeve, annual rebalancing."""
    from scripts.robust.near_close import START, w1545

    rows = []
    main_core = (OUT / "core.txt").read_text(encoding="utf-8").splitlines()[0]
    core = CORES.get(main_core) or parse_core(main_core)
    for key in KEYS:
        p = P(key)
        Cf, Of, first = load_panels(set(p.C.columns) | set(core))
        C, O = Cf.loc[first:], Of.loc[first:]
        rf = risk_free(C.index)
        try:
            W15 = w1545(key).reindex(columns=p.W.columns, fill_value=0.0)
        except Exception as e:  # noqa: BLE001
            print("no 15:45 weights for", key, e)
            continue
        for lab, w, ex in (("close ideal", p.W, "close"), ("15:45 signal → MOC", W15, "close"), ("close → open", p.W, "next_open")):
            for f in (0.2, 1.0):
                r = pf.simulate_core_sleeve(w, O, C, core, sleeve=f, policy="annual", exec=ex, start=START)
                n = r.stats("net", rf)
                rows.append({"key": key, "strategy": SHORT[key], "mode": lab, "sleeve": f, "CAGR after tax (liq.)": n["cagr_liq"],
                             "Sharpe after tax − rf": n["sharpe"], "Max DD after tax": n["max_dd"]})
    pd.DataFrame(rows).to_csv(OUT / "portfolio_modes.csv", index=False)


# ---------------------------------------------------------------- 5. figures and report
def _fmt(df: pd.DataFrame, f2=(), raw=(), money=(), pp=()) -> pd.DataFrame:
    out = df.copy().astype(object)
    for c in df.columns:
        if c in raw or not pd.api.types.is_numeric_dtype(df[c]):      # pandas 3: text is dtype "str", not object
            continue
        if c in f2:
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:.2f}")
        elif c in money:
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:,.0f}")
        elif c in pp:
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:+.2f}")
        else:
            out[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:.1%}")
    return out


def _tbl(df, **kw) -> str:
    return '<div class="wrap">' + _fmt(df, **kw).to_html(classes="t", border=0, index=False, escape=False) + "</div>"


def figures(main_core: str):
    import matplotlib.ticker as mtick

    from tbt.report import INK2, PALETTE, plt

    FIG.mkdir(parents=True, exist_ok=True)
    pct = mtick.PercentFormatter(1.0, decimals=0)

    def save(fig, name):
        fig.savefig(FIG / name, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print("ok", name)

    # variant curves (after tax) × QQQ
    fig, ax = plt.subplots(figsize=(11, 5.5))
    cols = PALETTE + ["#7a7975"]
    for k, col in zip(KEYS, cols):
        p_ = OUT / f"{k}_equity.csv"
        if not p_.exists():
            continue
        e = pd.read_csv(p_, index_col=0, parse_dates=True)
        s = e["net"].loc[common_start():]
        (s / s.iloc[0]).plot(ax=ax, color=col, lw=1.3, label=SHORT[k])
        last = e
    q = last["qqq"].loc[common_start():]
    (q / q.iloc[0]).plot(ax=ax, color="#0b0b0b", lw=1.6, ls="--", label="B&H QQQ (pre-tax)")
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:g}x"))
    ax.set_title("Variants with 3x ETFs, close→open execution, annual tax (US$ 1 initial)")
    ax.legend(loc="upper left", ncol=2, fontsize=8.5)
    ax.set_xlabel("")
    save(fig, "fig12_3x_curves.png")

    # execution modes
    m = pd.read_csv(OUT / "modes.csv")
    m = m[m.key != "bh_qqq"]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    modes = list(dict.fromkeys(m["mode"]))
    x = np.arange(len(KEYS))
    for j, md in enumerate(modes):
        v = m[m["mode"] == md].set_index("key")["CAGR after tax (liq.)"].reindex(KEYS)
        ax.bar(x + (j - 1) * 0.27, v, 0.25, color=PALETTE[j], label=md)
    qq = pd.read_csv(OUT / "modes.csv").set_index("key").loc["bh_qqq", "CAGR after tax (liq.)"]
    ax.axhline(qq, color=INK2, lw=1, ls="--")
    ax.text(-0.45, qq, "B&H QQQ", va="bottom", ha="left", color=INK2, fontsize=9)
    ax.set_xticks(x, [SHORT[k] for k in KEYS], rotation=20, ha="right")
    ax.yaxis.set_major_formatter(pct)
    ax.set_title("CAGR after tax (liquidating) by execution mode, 2016 → today")
    ax.legend(loc="upper right", fontsize=9)
    save(fig, "fig13_3x_modes.png")

    # total portfolio: CAGR × max DD by sleeve
    g = pd.read_csv(OUT / "portfolio.csv")
    g = g[(g.core == main_core) & g["rebalancing"].isin(["—", "annual"]) & (g.sleeve < 1)]
    fig, ax = plt.subplots(figsize=(10, 5.8))
    for k, col in zip(KEYS, cols):
        d = g[g.key == k].sort_values("sleeve")
        ax.plot(-d["Max DD after tax"], d["CAGR after tax (liq.)"], "-o", color=col, lw=1.2, ms=4, label=SHORT[k])
        last = d.iloc[-1]
        ax.annotate("30%", (-last["Max DD after tax"], last["CAGR after tax (liq.)"]), fontsize=7.5, color=col,
                    xytext=(3, 2), textcoords="offset points")
    for k, ls in (("bh_qqq", ":"), ("bh_tqqq", "--")):          # references: just hold the ETF in the sleeve
        d = g[g.key == k].sort_values("sleeve")
        if len(d):
            ax.plot(-d["Max DD after tax"], d["CAGR after tax (liq.)"], ls, color="#7a7975", lw=1.5, marker="x", ms=5,
                    label=SHORT[k])
    b = g[g.sleeve == 0].iloc[0]
    ax.plot(-b["Max DD after tax"], b["CAGR after tax (liq.)"], "s", color="#0b0b0b", ms=8)
    ax.annotate("core without the sleeve", (-b["Max DD after tax"], b["CAGR after tax (liq.)"]), xytext=(6, -12),
                textcoords="offset points", fontsize=9)
    ax.xaxis.set_major_formatter(pct)
    ax.yaxis.set_major_formatter(pct)
    ax.set_xlabel("max drawdown of the total portfolio (after tax)")
    ax.set_ylabel("CAGR after tax, liquidating")
    ax.set_title(f"Total portfolio: {main_core} core + sleeve of 0, 10, 20 and 30% (annual rebalancing)")
    ax.legend(loc="lower right", fontsize=8.5, ncol=2)
    save(fig, "fig14_3x_portfolio.png")

    # Monte Carlo of the total portfolio
    d = pd.read_csv(OUT / "portfolio_mc_dist.csv")
    show = [k for k in ("fdn_xlu", "blend3x_a", "blend3x_c", "blend") if k in set(d.key)]
    fig, axes = plt.subplots(1, len(show), figsize=(3.4 * len(show), 4.4), sharey=True)
    for ax, k in zip(np.atleast_1d(axes), show):
        dd = d[d.key == k]
        fr = sorted(dd.f.unique())
        bp = ax.boxplot([dd[dd.f == f].cagr for f in fr], whis=(5, 95), showfliers=False, patch_artist=True,
                        tick_labels=[f"{f:.0%}" for f in fr], medianprops={"color": "#0b0b0b"})
        for patch, col in zip(bp["boxes"], ["#c9c8c3"] + PALETTE[:3]):
            patch.set_facecolor(col)
            patch.set_alpha(0.75)
        ax.set_title(SHORT[k], fontsize=10)
        ax.set_xlabel("sleeve")
        ax.yaxis.set_major_formatter(pct)
    np.atleast_1d(axes)[0].set_ylabel("10-year total-portfolio CAGR (after tax)")
    fig.suptitle("Joint Monte Carlo (block bootstrap, 10 years): box = p25–p75, whiskers = p5–p95", x=0.01, ha="left",
                 fontsize=11)
    save(fig, "fig15_3x_montecarlo.png")

    # simulated history since 2007
    p_ = OUT / "ext_equity.csv"
    if p_.exists():
        e = pd.read_csv(p_, index_col=0, parse_dates=True)
        fig, ax = plt.subplots(figsize=(11, 5))
        for k, col in zip(KEYS, cols):
            if k in e:
                s = e[k].dropna()
                (s / s.iloc[0]).plot(ax=ax, color=col, lw=1.2, label=SHORT[k])
        s = e["QQQ"].dropna()
        (s / s.iloc[0]).plot(ax=ax, color="#0b0b0b", lw=1.6, ls="--", label="B&H QQQ")
        ax.axvspan(pd.Timestamp("2007-10-09"), pd.Timestamp("2009-03-09"), color="#e34948", alpha=0.08)
        ax.axvline(pd.Timestamp("2010-02-11"), color=INK2, lw=0.8, ls=":")
        ax.text(pd.Timestamp("2010-03-15"), ax.get_ylim()[0] * 1.3 if ax.get_ylim()[0] > 0 else 0.3, "TQQQ starts to exist",
                fontsize=8.5, color=INK2)
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda v, _: f"{v:g}x"))
        ax.set_title("Extended history with 3x ETFs simulated before they existed (after tax; band = 2008 crisis)")
        ax.legend(loc="upper left", ncol=2, fontsize=8.5)
        ax.set_xlabel("")
        save(fig, "fig16_3x_simulated_2008.png")


CSS = """body{background:#fcfcfb;color:#0b0b0b;font:14px/1.5 system-ui,sans-serif;padding:24px 16px;max-width:1500px;margin:auto}
.wrap{overflow-x:auto;margin:8px 0 18px} table.t{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:12.5px}
.t th,.t td{padding:5px 8px;border-bottom:1px solid #e6e5e0;text-align:right;white-space:nowrap} .t td:first-child,.t th:first-child{text-align:left}
.t th{color:#52514e;font-weight:600} a{color:#2a78d6} .sub{color:#52514e;max-width:1000px} h2{margin-top:36px} img{max-width:100%}
.box{background:#f3f2ee;border-left:3px solid #eb6834;padding:10px 14px;max-width:1000px;margin:14px 0} details{margin:10px 0}
p,li{max-width:1000px}"""


def cmd_html(a):
    core_txt = (OUT / "core.txt").read_text(encoding="utf-8").split("\n")
    main_core, st = core_txt[0], core_txt[1]
    figures(main_core)
    parts = []
    rec = OUT / "recommendation.html"
    if rec.exists():
        parts.append("<h2>Recommendation</h2>" + rec.read_text(encoding="utf-8"))
    F2 = ("Sharpe − rf", "Sharpe after tax − rf", "Sortino after tax", "Sharpe after tax", "turns/year", "orders/year",
          "different signal (days/year)", "Δ Sharpe after tax − rf", "rebalances/year", "beta vs the core",
          "correlation", "correlation on the core's down days", "correlation on the worst 5% of days", "L",
          "daily correlation", "OOS Sharpe − rf", "QQQ: OOS Sharpe − rf", "QQQ: Sharpe − rf", "perturb.: Sharpe p5",
          "permutation p", "PSR > QQQ", "DSR (screening)", "DSR (universe)", "Sharpe − QQQ paired", "Sharpe − QQQ p (JK-M)")
    RAW = ("from", "to", "since", "OOS since", "exists since", "blocks (days)", "recovery (days)", "initial capital")

    # 1. variants on their own
    rs = OUT / "summary.csv"
    if rs.exists():
        r = pd.read_csv(rs)
        r["strategy"] = [f'<a href="leveraged_3x/{rep}">{_h.escape(SHORT.get(k, n))}</a>'
                         for rep, k, n in zip(r["report"], r["key"], r["strategy"])]
        c1 = ["strategy", "since", "CAGR", "CAGR after tax (liq.)", "QQQ: CAGR after tax (liq.)", "Sharpe after tax − rf",
              "QQQ: Sharpe − rf", "Max DD", "QQQ: Max DD", "worst year after tax", "turns/year", "orders/year"]
        c2 = ["strategy", "OOS since", "OOS CAGR after tax (liq.)", "QQQ: OOS CAGR after tax (liq.)", "OOS Sharpe − rf",
              "QQQ: OOS Sharpe − rf", "perturb.: Sharpe p5", "perturb.: % ≥ original", "permutation p", "PSR > QQQ",
              "DSR (screening)", "DSR (universe)", "Sharpe − QQQ paired", "Sharpe − QQQ p (JK-M)", "3y: % windows > QQQ"]
        c3 = ["strategy", "MC10y CAGR p5", "MC10y CAGR median", "MC10y P(>QQQ gross)", "MC10y P(>QQQ liq. after tax)",
              "MC10y P(DD < −40%)", "synthetic20 CAGR after tax median", "synthetic20 P(>B&H)",
              "synthetic20 P(after tax > B&H after tax)", "synthetic20 DD median", "synthetic20 P(DD < B&H)"]
        parts.append("<h2>1. Each variant on its own (close→open execution, 5 bps)</h2>"
                     "<p class='sub'>Maximum history of each one (TQQQ exists since Feb/2010, so they start in 2011). "
                     "The “QQQ:” columns are buy &amp; hold over the same window and on the same tax basis. "
                     "Click the name for the full report (delay × cost from 0 to 50 bps, regimes, tax by year, orders).</p>"
                     '<img src="figures/fig12_3x_curves.png">' + _tbl(r[c1], f2=F2, raw=RAW) +
                     "<h3>Out of sample and statistical tests</h3>"
                     "<p class='sub'>OOS = after the author's last edit. The 3x components were chosen by looking at this "
                     "period, so it is not out of sample for our choice. DSR = Sharpe deflated by the "
                     "number of trials (screening ≈ 400, universe ≈ 1,900); ≥ 0.95 would be robust.</p>" +
                     _tbl(r[c2], f2=F2, raw=RAW) +
                     "<h3>Monte Carlo (10 years) and synthetic markets with 20-day blocks</h3>" + _tbl(r[c3], f2=F2, raw=RAW))
    s120 = OUT / "summary_synth120.csv"
    if s120.exists():
        s = pd.read_csv(s120, index_col=0)
        s.insert(0, "strategy", [SHORT.get(k, k) for k in s.index])
        parts.append("<h3>Synthetic markets with 120-day blocks (preserves long trends)</h3>" +
                     _tbl(s, f2=("Sharpe median",)))

    # 2. modes
    m = pd.read_csv(OUT / "modes.csv").drop(columns=["key"])
    parts.append("<h2>2. Three execution modes (Mar/2016 → today)</h2>"
                 "<p class='sub'>“close ideal” is what Composer shows (signal and execution at the same close, impossible "
                 "in practice). “15:45 signal → MOC” computes the signal with the actual 15:45 ET price and executes in the "
                 "closing auction: it requires automation or being at the computer at that time. “close → open” is the manual "
                 "no-rush execution (signal in the evening, order at the next open).</p>"
                 '<img src="figures/fig13_3x_modes.png">' + _tbl(m, f2=F2, raw=RAW))

    # 3. simulated history
    if (OUT / "ext.csv").exists():
        e = pd.read_csv(OUT / "ext.csv").drop(columns=["key"])
        cal = pd.read_csv(OUT / "ext_calibration.csv")
        ep = pd.read_csv(OUT / "ext_portfolio.csv").drop(columns=["key"])
        parts.append("<h2>3. What about 2008? Extended history with simulated 3x ETFs</h2>"
                     "<div class='box'>Simulation, not history. Before it existed, each leveraged ETF was rebuilt as "
                     "L × the index's daily return − (L−1) × interest − drag calibrated over the real period. The model ignores "
                     "the 2008 funding stress (more expensive swaps, wide spreads, risk of the fund closing): "
                     "treat the drawdowns below as an optimistic floor.</div>"
                     '<img src="figures/fig16_3x_simulated_2008.png">' + "<h3>Model calibration</h3>" +
                     _tbl(cal, f2=F2, raw=RAW) + "<h3>Strategies over the extended history</h3>" + _tbl(e, f2=F2, raw=RAW) +
                     "<h3>Total portfolio through 2008 (70/20/10 core with SPY instead of VOO, annual rebalancing)</h3>"
                     + _tbl(ep, f2=F2, raw=RAW))

    # 4. whole shares
    if (OUT / "whole_shares.csv").exists():
        w = pd.read_csv(OUT / "whole_shares.csv")
        h = w[w["window"] == "full history"]
        piv = h.pivot_table(index=["strategy", "commission"], columns="initial capital", values="cost p.p./year", sort=False)
        piv.columns = [f"US$ {int(c):,}" for c in piv.columns]
        piv = piv.reset_index()
        extra = h[h["commission"].str.startswith("IBKR tiered")].pivot_table(index="strategy", columns="initial capital",
                                                                            values="mean cash", sort=False)
        extra.columns = [f"US$ {int(c):,}" for c in extra.columns]
        sw = w[w["window"] != "full history"]
        sw = sw[sw["commission"].str.startswith("IBKR tiered")]
        swp = sw.pivot_table(index=["strategy", "window"], columns="initial capital", values="cost p.p./year", sort=False)
        swp.columns = [f"US$ {int(c):,}" for c in swp.columns]
        parts.append("<h2>4. Whole shares and IBKR minimum commission</h2>"
                     "<p class='sub'>MOC/LOC orders and the open do not accept fractional shares. The simulation uses the real "
                     "share price on each date (rebuilt from splits), cash dividends and the per-order commission. "
                     "Values are the after-tax CAGR loss, in p.p. per year, versus fractional execution with no minimum "
                     "commission. The “initial capital” is that of the tactical SLEEVE, not of the whole portfolio.</p>" +
                     _tbl(piv, pp=tuple(piv.columns[2:])) + "<h3>Mean idle cash (whole shares, tiered)</h3>" +
                     _tbl(extra.reset_index()) +
                     ("<h3>Swap QQQ for QQQM and SPY for SPYM (ex-SPLG), 2021 → today, tiered</h3>" +
                      _tbl(swp.reset_index(), pp=tuple(swp.columns)) if len(swp) else ""))

    # 5. total portfolio
    g = pd.read_csv(OUT / "portfolio.csv")
    gm = g[g["core"] == main_core]
    cols = ["strategy", "sleeve", "rebalancing", "CAGR", "CAGR after tax (liq.)", "Δ CAGR after tax (liq.)", "Sharpe after tax − rf",
            "Δ Sharpe after tax − rf", "Sortino after tax", "Max DD after tax", "worst year after tax", "Ulcer", "recovery (days)",
            "final sleeve", "max sleeve", "rebalances/year", "tax paid (US$ per 100k)"]
    b = gm[gm["sleeve"] == 0].iloc[[0]].assign(strategy="core without the sleeve")
    an = gm[(gm["rebalancing"] == "annual")]
    parts.append(f"<h2>5. Total portfolio: {_h.escape(main_core)} core + tactical sleeve ({st} → today)</h2>"
                 "<div class='box'>The long-term core was not specified in the request: I used the example from the brief "
                 f"({_h.escape(main_core)}) and repeated the calculation with 100% VOO and 60/40. For your own core: "
                 "<code>python -m scripts.portfolio.leveraged_3x port --core \"VOO=0.6,BND=0.3,GLD=0.1\"</code>.</div>"
                 "<p class='sub'>A single account: the 15% tax applies to the gain realized in the year on both sides, "
                 "including the sales made to rebalance. All numbers after tax, liquidating at the end. "
                 "Δ = difference versus the core without the sleeve. Sharpe in excess of the T-bill (BIL).</p>"
                 '<img src="figures/fig14_3x_portfolio.png">' "<h3>Annual rebalancing</h3>" +
                 _tbl(pd.concat([b, an])[cols], f2=F2, raw=RAW, money=("tax paid (US$ per 100k)",)))
    cmp_ = gm[gm["sleeve"].isin(SLEEVES)].pivot_table(index=["strategy", "sleeve"], columns="rebalancing", sort=False,
                                                      values=["CAGR after tax (liq.)", "Max DD after tax", "Sharpe after tax − rf", "max sleeve"])
    cmp_.columns = [f"{a_}: {b_}" for a_, b_ in cmp_.columns]
    parts.append("<h3>Rebalancing rule between the sleeve and the core</h3>"
                 "<p class='sub'>“never” lets the sleeve grow on its own (the “max sleeve” column shows how far it got); "
                 "“annual” returns to target on the 1st trading day of the year; “band” rebalances when the sleeve drifts 5 p.p. from target.</p>" +
                 _tbl(cmp_.reset_index(), f2=tuple(c for c in cmp_.columns if c.startswith("Sharpe"))))
    # marginal gain per sleeve step
    mg = []
    for k in PORT_KEYS:
        d = pd.concat([gm[(gm.key == k) & (gm["sleeve"] == 0)], an[an.key == k]]).sort_values("sleeve")
        d = d[d["sleeve"] < 1]
        for i in range(1, len(d)):
            mg.append({"strategy": SHORT[k], "step": f"{d['sleeve'].iloc[i-1]:.0%} → {d['sleeve'].iloc[i]:.0%}",
                       "Δ CAGR after tax": d["CAGR after tax (liq.)"].iloc[i] - d["CAGR after tax (liq.)"].iloc[i - 1],
                       "Δ Sharpe": d["Sharpe after tax − rf"].iloc[i] - d["Sharpe after tax − rf"].iloc[i - 1],
                       "Δ Max DD": d["Max DD after tax"].iloc[i] - d["Max DD after tax"].iloc[i - 1]})
    mg = pd.DataFrame(mg)
    rk = pd.read_csv(OUT / "portfolio_risk.csv")
    rk = rk[rk["core"] == main_core].drop(columns=["core", "key"])
    parts.append("<h3>Marginal gain of each 10 p.p. step (annual rebalancing)</h3>" + _tbl(mg, f2=("Δ Sharpe",)) +
                 "<h3>Correlation with the core and contribution to risk</h3>"
                 "<p class='sub'>“risk share” = how much of the total portfolio's variance comes from the sleeve. A 20% sleeve "
                 "that accounts for 50% of the risk weighs like half the portfolio on bad days.</p>" + _tbl(rk, f2=F2, raw=RAW))
    mc = pd.read_csv(OUT / "portfolio_mc.csv")
    mcs = mc[(mc["core"] == main_core) & (mc["scenario"] != "historical") & (mc["sleeve"] > 0)].drop(
        columns=["core", "key", "rebalancing", "blocks (days)", "final sleeve median"])
    mcm = mc[(mc["core"] == main_core) & (mc["scenario"] == "historical")].drop(columns=["core", "key", "scenario"])
    parts.append("<h3>Total-portfolio Monte Carlo (10 years, joint bootstrap)</h3>"
                 "<p class='sub'>Resamples blocks of the core's and the strategy's daily returns together, which preserves "
                 "the correlation in drawdowns. Assumes the future looks like 2011–2026, a period without a crisis like "
                 "2008 and in which these strategies were chosen for having done well: it is a ceiling, not a forecast.</p>"
                 '<img src="figures/fig15_3x_montecarlo.png">' +
                 _tbl(mcm[(mcm["rebalancing"] == "annual") & (mcm["blocks (days)"] == 20)], raw=RAW) +
                 "<h3>What if the edge is smaller than in the backtest?</h3>"
                 "<p class='sub'>Same Monte Carlo (annual rebalancing, 20-day blocks), taking from the strategy half "
                 "of its mean return or all of its edge over the core (same mean daily return, with its own volatility "
                 "and correlation). This is the test that matters, because the backtest was chosen for having done well.</p>" +
                 _tbl(mcs, raw=RAW) +
                 "<details><summary>120-day blocks and other rebalancing rules</summary>" +
                 _tbl(mcm[~((mcm["rebalancing"] == "annual") & (mcm["blocks (days)"] == 20))], raw=RAW) + "</details>")
    pm = OUT / "portfolio_modes.csv"
    if pm.exists() and len(pd.read_csv(pm)):
        x = pd.read_csv(pm)
        pv = x.pivot_table(index=["strategy", "sleeve"], columns="mode", values=["CAGR after tax (liq.)", "Max DD after tax"], sort=False)
        pv.columns = [f"{a_}: {b_}" for a_, b_ in pv.columns]
        parts.append("<h3>Does the execution mode matter for the total portfolio? (2016 → today, annual rebalancing)</h3>" +
                     _tbl(pv.reset_index()))
    others = [c for c in g["core"].unique() if c != main_core]
    for oc in others:
        go = g[(g["core"] == oc)]
        bo = go[go["sleeve"] == 0].iloc[[0]].assign(strategy="core without the sleeve")
        parts.append(f"<details><summary>Other core: {_h.escape(oc)} (annual rebalancing)</summary>" +
                     _tbl(pd.concat([bo, go[go["rebalancing"] == "annual"]])[cols], f2=F2, raw=RAW,
                          money=("tax paid (US$ per 100k)",)) + "</details>")
    parts.append("<h2>How to reproduce</h2><pre>" + _h.escape(__doc__.split("\n\n")[1]) + "</pre>")
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>3x variants and total portfolio</title>
<style>{CSS}</style></head><body>
<h1>Variants with 3x ETFs and total-portfolio evaluation</h1>
<p class="sub">Brazilian investor, US ETFs at IBKR. 15% tax on the net profit realized in the year, average cost,
no offsetting of losses from earlier years. Everything is shown pre-tax and after tax; “(liq.)” = liquidating everything on the last day.</p>
<div class="box"><b>Read before the numbers.</b> All of the history is in-sample for the symphonies' authors. The 3x
components were chosen by us looking at recent performance (including the “OOS” period), which inflates what follows.
A Sharpe measured over 2 to 4 years has a confidence interval of ±0.7 or more. TQQQ only exists since 2010: none
of these strategies went through a crisis like 2008 with real money.</div>
{''.join(parts)}
</body></html>"""
    Path("output/portfolio/leveraged_3x/leveraged_3x.html").write_text(doc, encoding="utf-8")
    print("Report:", Path("output/portfolio/leveraged_3x/leveraged_3x.html").resolve())


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["modes", "ext", "shares", "port", "portmodes", "html"])
    ap.add_argument("--jobs", type=int, default=9)
    ap.add_argument("--paths", type=int, default=2000, help="Monte Carlo paths for the total portfolio")
    ap.add_argument("--core", default=None, help='long-term core, e.g.: "VOO=0.7,BND=0.2,GLD=0.1"')
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    {"modes": cmd_modes, "ext": cmd_ext, "shares": cmd_shares, "port": cmd_port, "portmodes": cmd_portmodes,
     "html": cmd_html}[a.cmd](a)


if __name__ == "__main__":
    main()
