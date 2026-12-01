"""Final stage of the Blend 4 optimization: risk frontier, H7, synthetics, MOC, DSR, figures.

    uv run python -m scripts.blend4.optimize_blend4_final front h7 synth pert moc dsr merge verdict figs

Depends on `python -m scripts.blend4.optimize_blend4 all` (trials_h1..h6.csv and ret_h*.pkl in output/blend4/optimization/).
"""
from __future__ import annotations

import glob
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from tbt import portfolio as pf
from tbt import robust as rb
from tbt.composer import Symphony
from scripts.blend4 import optimize_blend4 as m

OUT = m.OUT
FIG = Path("reports/figures")
G3 = {k: 1 / 3 for k in ("r2", "r3", "r4")}

# Finalists: those not rejected outright + the simplest risk alternatives.
FIN = {
    "reference": m.ref_w,
    "without Simple S&P 500 (3 rules)": lambda dt, v: m.lever(m.mix(dt, G3), v),
    "risk parity L=91": lambda dt, v: m.lever(m.mix(dt, m.rule_weights(dt, "erc", 91)), v),
    "1/max drawdown L=871": lambda dt, v: m.lever(m.mix(dt, m.rule_weights(dt, "invdd", 871)), v),
    "QLD→TQQQ only (QQQ stays QQQ)": lambda dt, v: m.remap(m.mix(dt), m.lev_map(1.0, ("QLD",))),
    "50/50 mix (λ=0.5)": lambda dt, v: m.remap(m.mix(dt), m.lev_map(0.5)),
    "vol target (10% / 20%)": lambda dt, v: m.vol_target(dt, v, 0.20 if v == "l" else 0.10),
}


def trials() -> pd.DataFrame:
    return pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(OUT / "trials_h[1-7].csv")))], ignore_index=True)


def cands() -> pd.DataFrame:
    return pd.concat([pd.read_csv(f) for f in sorted(glob.glob(str(OUT / "candidates_h[1-6].csv")))], ignore_index=True)


# ---------------------------------------------------------------- risk frontier
def frontier() -> pd.DataFrame:
    """'Only touch the leverage' frontier: Blend 4 + cash, Blend 4, partial remap λ, leveraged."""
    t = trials()
    a = t[(t.hyp == "h2") & (t.version == "u") & t.family.isin(["cash", "lambda"])]
    f = a[["config", "cagr_ir", "sh_ir", "dd_ir"]].sort_values("cagr_ir").drop_duplicates("cagr_ir")
    return f.reset_index(drop=True)


def cmd_front():
    f = frontier()
    f.to_csv(OUT / "frontier.csv", index=False)
    c = cands()
    r = pd.read_csv(OUT / "reference.csv").set_index("version")
    c["d_cagr_ir"] = [x - r.loc[v, "cagr_ir"] for x, v in zip(c.cagr_ir, c.version)]
    c["dd_frontier"] = np.interp(c.cagr_ir, f.cagr_ir, f.dd_ir)
    c["ddd_frontier"] = c.dd_ir - c.dd_frontier            # > 0: drops less than just deleveraging to the same CAGR
    final = []
    for _, x in c.iterrows():
        v = x.verdict
        on_frontier = x.hyp == "h2" and x.family in ("lambda", "cash")
        if v != "rejected" and on_frontier:
            v = "risk choice"                                  # it is the frontier itself: less leverage, not an improvement
        elif v != "rejected" and x.d_cagr_ir < -0.01 and x.ddd_frontier < 0.01 and x.dsh < 0.02:
            v = "rejected (only deleverages)"
        elif v == "accepted" and x.d_cagr_ir < -0.01 and x.ddd_frontier < 0.01:
            v = "rejected (loses to the frontier)"
        final.append(v)
    c["final_verdict"] = final
    c.to_csv(OUT / "candidates.csv", index=False)
    pd.set_option("display.width", 250)
    print(f.round(3).to_string(index=False))
    x = c[c.verdict != "rejected"][["hyp", "config", "version", "cagr_ir", "sh_ir", "dd_ir", "d_cagr_ir", "dsh", "ddd",
                                    "ddd_frontier", "verdict", "final_verdict"]]
    print(x.assign(config=x.config.str.slice(0, 40)).round(3).to_string(index=False))
    print(c.final_verdict.value_counts())


# ---------------------------------------------------------------- H7: sleeve rebalancing
def cmd_h7():
    from scripts.portfolio.core_portfolio import CORES, stack_panels

    core = CORES["A: 55 GDE / 45 RSST"]
    dt = m.data(False)
    W = m.ref_w(dt, "l")
    Cf, Of, first = stack_panels(tuple(sorted(set(W.columns) | set(core) | {"QQQ"})), "structural")
    C, O = Cf.loc[first:], Of.loc[first:]
    st = max(pd.Timestamp(m.START), first)
    rf = dt.rf.reindex(C.index).fillna(0.0)
    pols = [("band 20–30% (reference)", "band", 0.05, 0.05), ("band ±4 p.p.", "band", 0.04, 0.04),
            ("band ±6 p.p.", "band", 0.06, 0.06), ("band ±8 p.p.", "band", 0.08, 0.08),
            ("band 15–35%", "band", 0.10, 0.10), ("band ±12 p.p.", "band", 0.12, 0.12),
            ("annual", "annual", 0.05, 0), ("never sells (only the contribution rebalances)", "never", 0.05, 0)]
    cen = [("no contribution", 100_000.0, 0.0), ("contribution of 1% of initial per month", 100_000.0, 1_000.0),
           ("contribution of 10% of initial per month", 10_000.0, 1_000.0)]
    rows, curves = [], {}
    for cn, ini, ap in cen:
        base = None
        for lab, pol, band, par in pols:
            r = pf.simulate_core_sleeve(W, O, C, core, sleeve=0.25, policy=pol, band=band, start=st, initial=ini,
                                        contrib=ap, contrib_mode="target", with_gross=False)
            n = r.stats("net", rf)
            sh = (r.net.sleeve / r.net.equity).iloc[252:]
            row = {"hyp": "h7", "family": pol, "config": f"{lab} | {cn}", "param": par, "version": "l",
                   "rule": lab, "scenario": cn, "cagr_ir": n["cagr_liq"], "sh_ir": n["sharpe"], "dd_ir": n["max_dd"],
                   "sleeve_min": float(sh.min()), "sleeve_max": float(sh.max()), "sleeve_mean": float(sh.mean()),
                   "sales_year": n["rebalances_yr"], "tax_paid_over_final": n["tax_paid"] / n["final_liq"]}
            if base is None:
                base = row
            row["dsh"], row["ddd"] = row["sh_ir"] - base["sh_ir"], row["dd_ir"] - base["dd_ir"]
            row["d_cagr_ir"] = row["cagr_ir"] - base["cagr_ir"]
            row["ok"] = bool(m.improves(row["dsh"], row["ddd"]))
            rows.append(row)
            curves[row["config"]] = r.net.unit.pct_change().iloc[1:]
    df = pd.DataFrame(rows)
    # Paired Monte Carlo (10 years, no contribution): same seed = same paths under every rule
    r0 = pf.simulate_core_sleeve(W, O, C, core, sleeve=0.0, start=st)
    rc = r0.gross.unit.pct_change().iloc[1:]
    rs = m.ref("l")["_r"]
    mc = {}
    for lab, pol, band, _ in pols:
        d = pf.joint_bootstrap(rc, rs, fractions=(0.0, 0.25), policy=pol, band=band, years=10, n_paths=1000, seed=3)
        mc[lab] = d[d.f == 0.25].set_index("path")
    b = mc[pols[0][0]]
    mrows = []
    for lab, x in mc.items():
        mrows.append({"rule": lab, "mc_cagr_med": x.cagr.median(), "mc_dd_med": x.max_dd.median(),
                      "mc_p_dd40": float((x.max_dd < -0.40).mean()), "mc_final_sleeve_med": x.sleeve_final.median(),
                      "mc_p_cagr_higher": float((x.cagr > b.cagr).mean()),
                      "mc_p_dd_smaller": float((x.max_dd > b.max_dd + 0.01).mean())})
    mcd = pd.DataFrame(mrows)
    df = df.merge(mcd, on="rule", how="left")
    df.to_csv(OUT / "trials_h7.csv", index=False)
    pd.DataFrame(curves).to_pickle(OUT / "ret_h7.pkl")
    pd.set_option("display.width", 250)
    print(df[["rule", "scenario", "cagr_ir", "sh_ir", "dd_ir", "sleeve_min", "sleeve_max", "sales_year", "dsh", "ddd",
              "d_cagr_ir"]].round(3).to_string(index=False))
    print(mcd.round(3).to_string(index=False))


# ---------------------------------------------------------------- synthetic markets (paired)
def make_dt(C: pd.DataFrame, O: pd.DataFrame) -> SimpleNamespace:
    syms = {k: Symphony(json.load(open(m.D / f"{i}_symphony.json", encoding="utf-8"))) for k, i in m.RULES.items()
            if k != "ac"}
    RW = {k: s.weights(C[sorted(s.tickers())]).reindex(C.index).fillna(0.0) for k, s in syms.items()}
    return SimpleNamespace(C=C, O=O, rf=C["BIL"].pct_change().fillna(0.0), RW=RW, long=False, first=C.index[0],
                           ret=C.pct_change().fillna(0.0), start=C.index[300])


def _synth_job(seed: int) -> list[dict]:
    dt = m.data(False)
    cols = sorted(set().union(*[set(w.columns) for k, w in dt.RW.items() if k != "ac"]) | set(m.LEV.values())
                  | {"QQQ", "SPY", "BIL", "SHY", "BND", "IEF", "TLT"})
    C, O = dt.C.loc[dt.first:, cols], dt.O.loc[dt.first:, cols]
    o, c = rb.synthetic_ohlc(O, C, 10 * 252 + 300, 20, np.random.default_rng(seed))
    sd = make_dt(c, o)
    rows = []
    for v in ("u", "l"):
        for name, build in FIN.items():
            s = m._st(build(sd, v), sd, sd.start, None)
            rows.append({"seed": seed, "version": v, "config": name, **{k: s[k] for k in ("cagr_ir", "sh_ir", "dd_ir")}})
    return rows


def cmd_synth(n: int = 160):
    with ProcessPoolExecutor(8) as ex:
        rows = [r for rr in ex.map(_synth_job, range(1000, 1000 + n)) for r in rr]
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "synthetic_paths.csv", index=False)
    out = []
    for v in ("u", "l"):
        p = df[df.version == v].pivot(index="seed", columns="config")
        for name in FIN:
            if name == "reference":
                continue
            dsh = p["sh_ir"][name] - p["sh_ir"]["reference"]
            ddd = p["dd_ir"][name] - p["dd_ir"]["reference"]
            dc = p["cagr_ir"][name] - p["cagr_ir"]["reference"]
            out.append({"version": v, "config": name, "synth_dsh_med": dsh.median(), "synth_ddd_med": ddd.median(),
                        "synth_dcagr_med": dc.median(), "synth_p_sh": float((dsh > 0).mean()),
                        "synth_p_dd": float((ddd > 0).mean()), "synth_p_accept": float(m.improves(dsh, ddd).mean())})
    s = pd.DataFrame(out)
    s.to_csv(OUT / "synthetic.csv", index=False)
    print(s.round(3).to_string(index=False))


# ---------------------------------------------------------------- MOC (secondary scenario)
def cmd_moc():
    dt = m.data(False)
    RW15 = {}
    for k in m.M4:
        w = pd.read_csv(f"data/intraday/w1545_{m.RULES[k]}.csv", index_col=0, parse_dates=True)
        RW15[k] = w.reindex(dt.C.index).fillna(0.0)
    d15 = SimpleNamespace(**{**vars(dt), "RW": RW15, "RWsig": dt.RW})
    kw = dict(exec="close", rebalance="threshold", min_change=1e-9)
    rows = []
    for v in ("u", "l"):
        for name, build in FIN.items():
            a = m._st(build(d15, v), d15, "2016-03-01", None, **kw)
            b = m._st(build(dt, v), dt, "2016-03-01", None)
            rows.append({"version": v, "config": name, "moc_cagr_ir": a["cagr_ir"], "moc_sh_ir": a["sh_ir"],
                         "moc_dd_ir": a["dd_ir"], "open_cagr_ir": b["cagr_ir"], "open_sh_ir": b["sh_ir"],
                         "open_dd_ir": b["dd_ir"]})
    df = pd.DataFrame(rows)
    for v in ("u", "l"):
        r = df[(df.version == v) & (df.config == "reference")].iloc[0]
        i = df.version == v
        df.loc[i, "moc_dsh"] = df.loc[i, "moc_sh_ir"] - r.moc_sh_ir
        df.loc[i, "moc_ddd"] = df.loc[i, "moc_dd_ir"] - r.moc_dd_ir
    df.to_csv(OUT / "moc.csv", index=False)
    print(df.round(3).to_string(index=False))


# ---------------------------------------------------------------- DSR by the total number of trials
def cmd_dsr():
    t = trials()
    n = len(t)
    R = pd.concat([pd.read_pickle(f) for f in sorted(glob.glob(str(OUT / "ret_h[1-6].pkl")))], axis=1)
    rf = m.data(False).rf
    from scripts.robust.robustness import trial_sharpes

    uni = trial_sharpes().get("universe", np.array([]))
    rows = []
    for v in ("u", "l"):
        ref = m.ref(v)["_r"]
        cols = [c for c in R.columns if c.endswith(f"|{v}")]
        Dm = R[cols].sub(ref, axis=0)
        sd = Dm.std()
        ds = (Dm.mean() / sd * np.sqrt(252))[sd > 1e-9].dropna()           # Sharpe of each trial's differential
        ds2 = ds[[not c.startswith(("h2|", "h6|")) for c in ds.index]]     # without those that only change the exposure
        raw = ((R[cols].mean() / R[cols].std()) * np.sqrt(252)).dropna()
        for name, lab in (("h5|without Simple S&P 500", "without Simple S&P 500 (3 rules)"),
                          ("h1|risk parity L=91", "risk parity L=91"), ("h1|1/max drawdown L=871", "1/max drawdown L=871"),
                          ("h2|QLD→TQQQ only (QQQ stays QQQ)", "QLD→TQQQ only (QQQ stays QQQ)"),
                          ("h6|vol target " + ("20.0%" if v == "l" else "10.0%") + " (20 d)", "vol target (10% / 20%)")):
            col = f"{name}|{v}"
            d = Dm[col].dropna()
            a = rb.deflated_sharpe(d, n_trials=n, trial_sharpes_annual=ds.to_numpy())
            b = rb.deflated_sharpe(R[col].dropna(), n_trials=n + len(uni),
                                   trial_sharpes_annual=np.concatenate([uni, raw.to_numpy()]))
            a2 = rb.deflated_sharpe(d, n_trials=n, trial_sharpes_annual=ds2.to_numpy())
            rows.append({"version": v, "config": lab, "n_trials": n, "sharpe_of_gain": a["sharpe_annual"],
                         "sharpe_by_chance": a["sharpe_expected_by_chance"], "DSR_gain": a["DSR"],
                         "sharpe_by_chance_ex_h2_h6": a2["sharpe_expected_by_chance"], "DSR_gain_ex_h2_h6": a2["DSR"],
                         "PSR_gain_undeflated": rb.psr(d, 0.0), "n_with_universe": n + len(uni),
                         "DSR_absolute_universe": b["DSR"]})
        b = rb.deflated_sharpe(ref, n_trials=n + len(uni), trial_sharpes_annual=np.concatenate([uni, raw.to_numpy()]))
        rows.append({"version": v, "config": "reference", "n_trials": n, "n_with_universe": n + len(uni),
                     "DSR_absolute_universe": b["DSR"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "dsr.csv", index=False)
    print(df.round(3).to_string(index=False))


def cmd_merge():
    t = trials()
    t.insert(0, "n", range(1, len(t) + 1))
    t.to_csv(OUT / "trials.csv", index=False)
    print("trials.csv:", len(t), "trials;", t.groupby("hyp").size().to_dict())


# ---------------------------------------------------------------- figures
def cmd_figs():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIG.mkdir(parents=True, exist_ok=True)

    # Color blindness: each curve has its own dash and width, and the label is written at the end of the line.
    sty = [("#111111", "-", 2.2), ("#0072B2", "--", 1.6), ("#D55E00", "-.", 1.6), ("#555555", ":", 1.8)]
    sets = {"l": ["reference", "without Simple S&P 500 (3 rules)", "50/50 mix (λ=0.5)", "1/max drawdown L=871"],
            "u": ["reference", "without Simple S&P 500 (3 rules)", "QLD→TQQQ only (QQQ stays QQQ)", "1/max drawdown L=871"]}
    tit = {"l": "Leveraged Blend 4", "u": "Blend 4"}
    for v, names in sets.items():
        fig, ax = plt.subplots(2, 1, figsize=(11, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
        for (col, ls, lw), name in zip(sty, names):
            e = m.evaluate(FIN[name], v, long_ok=False)
            eq = e["_eq"] / e["_eq"].iloc[0]
            dd = eq / eq.cummax() - 1
            lab = (tit[v] + " (reference)") if name == "reference" else name
            lab = f"{lab}: {e['cagr_ir']:.1%} p.a. after tax, Sharpe {e['sh_ir']:.2f}, drawdown {e['dd_ir']:.0%}"
            ax[0].plot(eq.index, eq, color=col, ls=ls, lw=lw, label=lab)
            ax[1].plot(dd.index, dd * 100, color=col, ls=ls, lw=lw)
        ax[0].set_yscale("log")
        ax[0].set_ylabel("equity after tax (start = 1, log scale)")
        ax[0].set_title(f"{tit[v]}: reference × candidates (signal at the close, order at the open, after tax)")
        ax[0].legend(loc="upper left", fontsize=9, frameon=False)
        ax[1].set_ylabel("drawdown from peak (%)")
        for a in ax:
            a.grid(alpha=0.3)
            a.axvline(pd.Timestamp(m.OOS_START), color="#888888", lw=0.8)
        ax[0].text(pd.Timestamp(m.OOS_START), ax[0].get_ylim()[0] * 1.15, "  out of sample →", fontsize=9)
        fig.tight_layout()
        fig.savefig(FIG / f"blend4opt_equity_dd_{'leveraged' if v == 'l' else 'blend4'}.png", dpi=130)
        plt.close(fig)
    f = pd.read_csv(OUT / "frontier.csv")
    c = pd.read_csv(OUT / "candidates.csv")
    fig, ax = plt.subplots(figsize=(10, 6.5))
    ax.plot(-f.dd_ir * 100, f.cagr_ir * 100, color="#111111", lw=2, marker="o", ms=4,
            label="frontier: only touch the leverage (cash ↔ Blend 4 ↔ leveraged)")
    mk = {"h1": "s", "h4": "v", "h5": "^", "h6": "D", "h2": "P"}
    x = c[~((c.hyp == "h2") & c.family.isin(["lambda", "cash"])) & (c.family != "alone")]
    for h, g in x.groupby("hyp"):
        kw = dict(color="#0072B2") if h == "h3" else dict(facecolors="none", edgecolors="#0072B2")
        ax.scatter(-g.dd_ir * 100, g.cagr_ir * 100, marker=mk.get(h, "x"), s=42, **kw,
                   label={"h1": "□ H1 weights between rules", "h2": "✚ H2 partial remap", "h4": "▽ H4 defense and PSQ",
                          "h5": "△ H5 composition", "h6": "◇ H6 risk layer", "h3": "× H3 turnover"}[h])
    lab = x[x.config.isin(["without Simple S&P 500", "without Pop Bot"]) | ((x.config == "QLD→TQQQ only (QQQ stays QQQ)") & (x.version == "l"))]
    for _, r in lab.iterrows():
        ax.annotate(r.config if " only" in r.config else f"{r.config} ({'lev.' if r.version == 'l' else 'M4'})", (-r.dd_ir * 100, r.cagr_ir * 100),
                    fontsize=8, xytext=(5, 4), textcoords="offset points")
    ax.set_xlabel("max drawdown after tax (%)  →  worse")
    ax.set_ylabel("CAGR after tax (% p.a.)")
    ax.set_title("Candidates against the frontier (above and left of the line = better than just changing the leverage)", fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=9, frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG / "blend4opt_frontier.png", dpi=130)
    plt.close(fig)
    print("figures in", FIG)


# ---------------------------------------------------------------- perturbation of the rules' parameters
def _pert_job(seed: int) -> list[dict]:
    dt = m.data(False)
    rng = np.random.default_rng(seed)
    RW = {}
    for k in m.M4:
        tree = json.load(open(m.D / f"{m.RULES[k]}_symphony.json", encoding="utf-8"))
        ov = rb.perturb_overrides(Symphony(tree), rng)
        s = Symphony(tree, overrides=ov)
        RW[k] = s.weights(dt.C[sorted(s.tickers())]).reindex(dt.C.index).fillna(0.0)
    d2 = SimpleNamespace(**{**vars(dt), "RW": RW})
    rows = []
    for v in ("u", "l"):
        for name, build in FIN.items():
            s = m._st(build(d2, v), d2, m.START, None)
            rows.append({"seed": seed, "version": v, "config": name, **{k: s[k] for k in ("cagr_ir", "sh_ir", "dd_ir")}})
    return rows


def _paired(df: pd.DataFrame, pre: str) -> pd.DataFrame:
    out = []
    for v in ("u", "l"):
        p = df[df.version == v].pivot(index="seed", columns="config")
        for name in FIN:
            if name == "reference":
                continue
            dsh = p["sh_ir"][name] - p["sh_ir"]["reference"]
            ddd = p["dd_ir"][name] - p["dd_ir"]["reference"]
            dc = p["cagr_ir"][name] - p["cagr_ir"]["reference"]
            out.append({"version": v, "config": name, f"{pre}_dsh_med": dsh.median(), f"{pre}_ddd_med": ddd.median(),
                        f"{pre}_dcagr_med": dc.median(), f"{pre}_p_sh": float((dsh > 0).mean()),
                        f"{pre}_p_dd": float((ddd > 0).mean()), f"{pre}_p_accept": float(m.improves(dsh, ddd).mean())})
    return pd.DataFrame(out)


def cmd_pert(n: int = 120):
    """The four rules with their parameters perturbed (windows ±20%, RSI ±5, thresholds ±25%): does the candidate's gain
    over the reference persist when both use the same perturbed rules?"""
    with ProcessPoolExecutor(8) as ex:
        rows = [r for rr in ex.map(_pert_job, range(500, 500 + n)) for r in rr]
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "perturbation_paths.csv", index=False)
    s = _paired(df, "pert")
    s.to_csv(OUT / "perturbation.csv", index=False)
    print(s.round(3).to_string(index=False))


MAPPING = {"without Simple S&P 500 (3 rules)": "without Simple S&P 500", "50/50 mix (λ=0.5)": "partial remap λ=0.5"}


def cmd_verdict():
    """Joins synthetics, perturbation and MOC to the finalists and closes the verdict: an 'accepted' that does not repeat the Sharpe
    gain (nor beat the frontier) in the synthetic markets becomes inconclusive."""
    c = pd.read_csv(OUT / "candidates.csv")
    c = c[[x for x in c.columns if not x.startswith(("synth_", "pert_", "moc_"))]]
    ex = pd.read_csv(OUT / "synthetic.csv").merge(pd.read_csv(OUT / "perturbation.csv"), on=["version", "config"])
    ex = ex.merge(pd.read_csv(OUT / "moc.csv")[["version", "config", "moc_cagr_ir", "moc_sh_ir", "moc_dd_ir", "moc_dsh",
                                                "moc_ddd"]], on=["version", "config"])

    def key(r):
        if r.config.startswith("vol target"):
            return "vol target 20.0% (20 d)" if r.version == "l" else "vol target 10.0% (20 d)"
        return MAPPING.get(r.config, r.config)

    ex["config"] = [key(r) for r in ex.itertuples()]
    c = c.merge(ex, on=["version", "config"], how="left")
    v = c.final_verdict.copy()
    fr = c.synth_p_sh.notna() & (c.final_verdict == "accepted") & (c.synth_p_sh < 0.5)
    v[fr] = "inconclusive (vanishes in synthetics)"
    c["final_verdict"] = v
    c.to_csv(OUT / "candidates.csv", index=False)
    print(c[c.synth_p_sh.notna()][["config", "version", "verdict", "final_verdict", "synth_p_sh", "synth_p_accept",
                                  "pert_p_sh", "pert_p_accept", "moc_dsh", "moc_ddd"]].round(3).to_string(index=False))
    print(c.groupby(["version", "final_verdict"]).size())


if __name__ == "__main__":
    for t in sys.argv[1:]:
        print(f"\n===== {t}")
        globals()[f"cmd_{t}"]()
