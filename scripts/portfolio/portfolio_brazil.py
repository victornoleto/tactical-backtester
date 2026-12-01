"""A/B/C portfolio for the Brazilian investor: contributions in R$, dollar assets converted by PTAX, 15% tax
on the gain in reais, and Brazilian fixed income (IMA-B, IMA-B 5 or CDI) as bucket C.

    uv run python -m scripts.portfolio.portfolio_brazil

Everything is measured in reais: the price of each US ETF becomes a price in R$ (price × the day's PTAX). That way the
taxable gain already includes the exchange-rate change, as in the Brazilian rule for investing abroad.
"""
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from scripts.portfolio import portfolio_m4ux as cm
from scripts.blend4 import optimize_blend4 as m
from scripts.data.anbima import ima
from scripts.data.bcb import sgs

warnings.filterwarnings("ignore")
OUT = Path("output/portfolio/brazil")
FIG = Path("reports/figures")
INI_IMA, INI_REAL = "2004-05-03", "1995-01-02"       # IMA-B exists since 04/30/2004; the real since Jul/1994
FS = [round(x, 1) for x in np.arange(0, 1.01, 0.1)]
BR = ("IMA-B", "IMA-B 5", "CDI")
AZ, VM, CZ, DK = "#0072B2", "#D55E00", "0.55", "0.2"


def panel():
    P, _ = cm.load_data()
    idx = P["idx"]
    fx = sgs(1).reindex(idx.union(sgs(1).index)).ffill().reindex(idx)
    f = fx.to_numpy()[:, None]
    cdi = (1 + sgs(12) / 100).cumprod()
    br = {"IMA-B": ima("IMA-B"), "IMA-B 5": ima("IMA-B 5"), "CDI": cdi}
    core = {t: (o * f[:, 0], c * f[:, 0]) for t, (o, c) in P["core"].items()}
    for k, s in br.items():
        v = s.reindex(idx.union(s.index)).ffill().reindex(idx).to_numpy(float)
        core[k] = (v, v)
    c = cdi.reindex(idx.union(cdi.index)).ffill().reindex(idx)
    ipca = (1 + sgs(433) / 100).cumprod()
    return {**P, "O": P["O"] * f, "C": P["C"] * f, "core": core, "rf": c.pct_change().fillna(0.0), "fx": fx,
            "ipca": ipca.reindex(idx.union(ipca.index)).ffill().reindex(idx)}, P


def R(P, a, b, c, bond="IMA-B", start=INI_IMA, end=None, **kw):
    return cm.run(P, start, end, **{**cm.abc(a, b, c, bond, core_sell=0.05), **kw})


def row(P, r):
    x = cm.measures(r, P["rf"])
    ip = P["ipca"].loc[r.equity.index[0]:r.equity.index[-1]]
    yrs = (ip.index[-1] - ip.index[0]).days / 365.25
    inf = (ip.iloc[-1] / ip.iloc[0]) ** (1 / yrs) - 1
    x["irr_real"] = (1 + x["irr"]) / (1 + inf) - 1
    for lab, (a, z) in {"2008": ("2007-10-09", "2009-03-09"), "covid": ("2020-02-19", "2020-03-23"), "2022": ("2021-11-19", "2022-12-28"),
                        "2025": ("2025-02-19", "2025-04-08")}.items():
        s = r.unit.loc[a:z]
        x["q_" + lab] = s.iloc[-1] / s.iloc[0] - 1 if len(s) > 1 else np.nan
    return x


def table(P, combos: dict, start=INI_IMA, **kw) -> pd.DataFrame:
    return pd.DataFrame({k: row(P, R(P, *v, start=start, **kw)) for k, v in combos.items()}).T


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    P, Pus = panel()
    fx, ip = P["fx"], P["ipca"]
    pd.set_option("display.width", 300, "display.max_columns", 40)
    cols = ["final", "contributed", "irr", "irr_real", "sharpe", "drawdown", "worst_year", "tax", "q_2008", "q_covid", "q_2022", "q_2025"]
    yrs = lambda a: (fx.index[-1] - pd.Timestamp(a)).days / 365.25                 # noqa: E731
    for a in (INI_REAL, INI_IMA):
        print(f"since {a}: dollar {fx.loc[a:].iloc[0]:.2f} → {fx.iloc[-1]:.2f} ({(fx.iloc[-1] / fx.loc[a:].iloc[0]) ** (1 / yrs(a)) - 1:.2%} p.a.), "
              f"IPCA {(ip.iloc[-1] / ip.loc[a:].iloc[0]) ** (1 / yrs(a)) - 1:.2%} p.a.")

    # 1. A × B in reais and in dollars (same rules, after tax), over both windows
    out = {}
    for ini in (INI_IMA, INI_REAL):
        TB = table(P, {f: (1 - f, f, 0.0) for f in FS}, start=ini)
        US = pd.DataFrame({f: cm.measures(cm.run(Pus, ini, **cm.abc(1 - f, f, 0, "IEF", core_sell=0.05)), Pus["rf"]) for f in FS}).T
        TB["irr_usd"], TB["drawdown_usd"], TB["sharpe_usd"] = US.irr, US.drawdown, US.sharpe
        TB.to_csv(OUT / f"sleeve_m4ux_{ini[:4]}.csv")
        out[ini] = TB
        print(f"\n== A × B in R$, since {ini} (contribution R$ 10k + R$ 1k/month, 15% tax) ==\n", TB[cols + ["irr_usd", "drawdown_usd"]].round(3).to_string())

    # 2. which fixed income in bucket C (B = 30%)
    rows = {}
    base = row(P, R(P, .7, .3, 0))
    for bond in BR + ("IEF", "ZROZ"):
        for c in (.1, .2, .3, .4):
            x = row(P, R(P, .7 - c, .3, c, bond))
            rows[(bond, c)] = {**{k: x[k] for k in cols}, "d_irr": x["irr"] - base["irr"], "d_drawdown": x["drawdown"] - base["drawdown"]}
    BC = pd.DataFrame(rows).T
    BC.to_csv(OUT / "fixed_income_choice.csv")
    print("\n== 70/30 without fixed income ==\n", pd.Series(base)[cols].round(3).to_string())
    print("\n== bucket C, with B = 30% ==\n", BC[["irr", "irr_real", "sharpe", "drawdown", "worst_year", "q_2008", "q_2022", "d_irr", "d_drawdown"]].round(3).to_string())

    # 3. C from 0 to 100% (A:B = 70:30), for each Brazilian fixed income
    TC = {}
    for bond in BR:
        TC[bond] = table(P, {c: (.7 * (1 - c), .3 * (1 - c), c) for c in FS}, bond=bond)
        TC[bond].to_csv(OUT / f"bucket_C_{bond.replace(' ', '').replace('-', '')}.csv")
        print(f"\n== C = {bond}, from 0 to 100% ==\n", TC[bond][cols].round(3).to_string())

    # 4. references in reais
    ref = {}
    for name, kw in (("100% CDI", dict(f=0.0, core_w=[1.0], core_cols=("CDI",))), ("100% IMA-B", dict(f=0.0, core_w=[1.0], core_cols=("IMA-B",))),
                     ("100% IMA-B 5", dict(f=0.0, core_w=[1.0], core_cols=("IMA-B 5",)))):
        ref[name] = row(P, cm.run(P, INI_IMA, **kw))
    for t in ("QQQ", "SPY"):
        dl = P["dl"]
        Q = {**P, "W": np.ones((len(P["idx"]), 1)), "O": dl.O[[t]].to_numpy(float) * fx.to_numpy()[:, None], "C": dl.C[[t]].to_numpy(float) * fx.to_numpy()[:, None]}
        ref[f"{t} only (in R$)"] = row(P, cm.run(Q, INI_IMA, f=1.0))
    RF = pd.DataFrame(ref).T
    RF.to_csv(OUT / "references.csv")
    print("\n== references, since 2004 ==\n", RF[cols].round(3).to_string())

    # figures
    FIG.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25,
                         "figure.dpi": 130, "savefig.bbox": "tight", "axes.titleweight": "bold"})
    x = [f * 100 for f in FS]
    T = out[INI_IMA]
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.8))
    for a, cr, cu, tit in ((ax[0], "irr", "irr_usd", "IRR per year (%)"), (ax[1], "sharpe", "sharpe_usd", "Sharpe"), (ax[2], "drawdown", "drawdown_usd", "Max drawdown (%)")):
        k = 1 if cr == "sharpe" else 100
        a.plot(x, T[cr] * k, "-o", color=AZ, lw=2, label="in reais (contributions in R$)")
        a.plot(x, T[cu] * k, "--s", color=VM, lw=1.6, label="in dollars (contributions in US$)")
        a.set_title(tit, loc="left"); a.set_xlabel("M4UX sleeve (%)")
    ax[0].legend(frameon=False)
    fig.suptitle("M4UX sleeve from 0% to 100%, 2004–2026, after tax (circle/solid: in reais; square/dashed: in dollars)", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "brazil_f01_sleeve_brl_usd.png"); plt.close(fig)

    fig, ax = plt.subplots(1, 3, figsize=(13, 3.8))
    for bond, ls, c, mk in (("IMA-B", "-", AZ, "o"), ("IMA-B 5", "--", VM, "s"), ("CDI", ":", DK, "^")):
        for a, col in zip(ax, ("irr", "drawdown", "worst_year")):
            a.plot(x, TC[bond][col] * 100, ls, marker=mk, color=c, lw=1.7, label=bond)
    for a, t in zip(ax, ("IRR per year (%)", "Max drawdown (%)", "Worst year (%)")):
        a.set_title(t, loc="left"); a.set_xlabel("fixed-income sleeve (%)"); a.legend(frameon=False)
    fig.suptitle("Bucket C in Brazilian fixed income, from 0% to 100% (the rest stays 70/30 between GDE/RSST and M4UX), in reais, 2004–2026", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "brazil_f02_bucket_c.png"); plt.close(fig)

    fig, ax = plt.subplots(2, 1, figsize=(11, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    for (name, r), ls, c, lw in zip((("GDE/RSST only", R(P, 1, 0, 0)), ("70/30", R(P, .7, .3, 0)), ("50/30/20 IMA-B 5", R(P, .5, .3, .2, "IMA-B 5")),
                                     ("100% CDI", cm.run(P, INI_IMA, f=0.0, core_w=[1.0], core_cols=("CDI",)))), ("-", "-", "--", ":"), (CZ, AZ, VM, DK), (3, 1.8, 1.6, 1.4)):
        ax[0].plot(r.equity, ls, color=c, lw=lw, label=name)
        ax[0].annotate(name, (r.equity.index[-1], r.equity.iloc[-1]), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9)
        ax[1].plot((r.unit / r.unit.cummax() - 1) * 100, ls, color=c, lw=min(lw, 1.6))
    ax[0].set_yscale("log"); ax[0].legend(frameon=False); ax[0].set_ylabel("equity (R$, log)"); ax[0].margins(x=0.13)
    ax[0].set_title(r"R\$ 10k initial + R\$ 1k per month, in reais, after tax", loc="left"); ax[1].set_ylabel("unit drawdown in R$ (%)")
    fig.tight_layout(); fig.savefig(FIG / "brazil_f03_curves.png"); plt.close(fig)


if __name__ == "__main__":
    main()
