"""Gaps for the Brazilian investor, measured in the extended simulator (audit/infra/sim2.py):
dividend withholding, tax computed in reais (PTAX), loss carry-over and whole shares.

    python -m audit.gaps.gap_brazil

Extra data in audit/data/ (downloaded by audit/gaps/fetch_extra.py): PTAX and yfinance without dividend adjustment.
The SIGNALS are always the project's (adjusted prices in cache); only the execution/accounting changes.
"""
import warnings

from audit.infra._common import OUT, ROOT, h, np, panels, pd, report

from tbt.sim import simulate
from audit.infra.sim2 import simulate2, summary
from scripts.robust.robustness import SPECS, Spec

warnings.filterwarnings("ignore")
YF = ROOT / "audit" / "data" / "yf"
TREASURY = {"BIL", "SHV", "SHY", "IEF", "TLT", "SGOV"}
MIXED_BOND = {"BND", "BSV"}


def real_panels(tickers, index):
    """Actual prices (split-adjusted only), dividends per share on the ex date and lot size.
    lot[t] = product of the splits AFTER t: 1 real share at t = `lot` shares on the current scale."""
    C, O, D, L = {}, {}, {}, {}
    for t in tickers:
        d = pd.read_csv(YF / f"{t}.csv", index_col="date", parse_dates=True)
        C[t], O[t], D[t] = d["close"], d["open"], d["div"]
        f = d["split"].where(d["split"] > 0, 1.0)
        L[t] = f[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    mk = lambda x, fill=None: pd.DataFrame(x).reindex(index)  # noqa: E731
    return mk(C), mk(O), mk(D).fillna(0.0), mk(L).ffill().bfill()


def div_tax(tickers, scenario):
    if scenario == "30% on everything":
        return {t: 0.30 for t in tickers}
    # with QII: Treasury interest exempt from US withholding, but taxed at 15% in Brazil
    return {t: (0.15 if t in TREASURY else 0.20 if t in MIXED_BOND else 0.30) for t in tickers}


def row(lab, s, rf=None):
    m = summary(s, rf)
    return {"scenario": lab, "CAGR gross": m["cagr_gross"], "CAGR after tax": m["cagr_net"], "CAGR after tax liquidated": m["cagr_liq_net"],
            "Sharpe after tax": m["sharpe_net"], "Max DD after tax": m["maxdd_net"], "tax paid / final equity": float(s.net.taxes["tax"].sum() / s.net.equity.iloc[-1])}


def fmt(df):
    out = df.copy().astype(object)
    for c in df:
        if df[c].dtype.kind == "f":
            out[c] = df[c].map((lambda v: f"{v:.2f}") if "Sharpe" in c else (lambda v: f"{v:.2%}"))
    return out


if __name__ == "__main__":
    ptax = pd.read_csv(ROOT / "audit" / "data" / "ptax.csv", index_col="date", parse_dates=True)["ptax_venda"]
    with report("gap_brazil"):
        h("0. Check of the extra data: yfinance total return (close + dividends) × the project's adjusted price")
        tick = sorted(set().union(*[Spec(SPECS[k]["ids"]).tickers() for k in ("blend", "qqq_2007")]) | {"QQQ", "SPY"})
        Ca, Oa = panels(tick, trim=False)
        Cr, Or, Dv, Lt = real_panels(tick, Ca.index)
        chk = []
        for t in tick:
            tr = ((Cr[t] + Dv[t]) / Cr[t].shift() - 1)
            j = pd.concat([tr, Ca[t].pct_change()], axis=1, keys=["yf", "proj"]).dropna().loc["2008-01-01":]
            yrs = len(j) / 252
            dy = (Dv[t].loc["2008-01-01":].sum() / Cr[t].loc["2008-01-01":].mean()) / yrs
            chk.append({"ticker": t, "corr": j.yf.corr(j.proj), "CAGR yf": (1 + j.yf).prod() ** (1 / yrs) - 1,
                        "CAGR project": (1 + j.proj).prod() ** (1 / yrs) - 1, "mean yield p.a.": dy,
                        "share today": Cr[t].iloc[-1], "splits since 2008": float(Lt[t].loc["2008-01-02"]) if pd.notna(Lt[t].loc["2008-01-02"]) else np.nan})
        print(pd.DataFrame(chk).set_index("ticker").round(4).to_string())
        print(f"PTAX: {ptax.loc['2008-06-10']:.2f} (Jun/2008) → {ptax.loc['2012-01-03']:.2f} (Jan/2012) → {ptax.iloc[-1]:.2f} (Nov/2026); "
              f"real depreciation since 2008: {(ptax.iloc[-1] / ptax.loc['2008-06-10']) ** (1 / 18.5) - 1:.1%} p.a.")

        all_rows = {}
        for key in ("blend", "simple_sp500", "beat_v2", "qld_ftlt", "pop_bot", "bh_qqq"):
            if key == "bh_qqq":
                name, tk = "B&H QQQ (from 2008-06)", ["QQQ"]
                C, O = panels(tk)
                W = pd.DataFrame({"QQQ": 1.0}, index=C.index)
                # 0.5% band: the B&H reinvests the dividend when cash exceeds it (otherwise the cash sits idle)
                start, base_kw = pd.Timestamp("2008-06-10"), dict(exec="close", cost_bps=0, rebalance="threshold",
                                                                  threshold=0.005)
            else:
                spec = Spec(SPECS[key]["ids"])
                name, tk = SPECS[key]["name"][:26], sorted(spec.tickers())
                C, O = panels(tk)
                W = spec(C)
                start, base_kw = C.index[260], dict(exec="next_open", cost_bps=5)
            Cr, Or, Dv, Lt = real_panels(tk, C.index)
            fx = ptax.reindex(C.index).ffill().bfill()
            sc = {}
            sc["A. project (adjusted, USD, no carry-over)"] = simulate2(W, O, C, start=start, **base_kw)
            sc["B. actual price + cash dividend, 0% tax on the dividend"] = simulate2(W, Or, Cr, start=start, div=Dv, div_tax=0.0, **base_kw)
            sc["C. B + 30% withheld on every dividend"] = simulate2(W, Or, Cr, start=start, div=Dv, div_tax=div_tax(tk, "30% on everything"), **base_kw)
            sc["D. B + 30% stocks / 15% Treasuries (QII) / 20% BND"] = simulate2(W, Or, Cr, start=start, div=Dv, div_tax=div_tax(tk, "qii"), **base_kw)
            sc["E. A + loss carry-over between years"] = simulate2(W, O, C, start=start, carry_loss=True, **base_kw)
            sc["F. A + tax computed in BRL (PTAX)"] = simulate2(W, O, C, start=start, fx=fx, **base_kw)
            sc["G. A + BRL + carry-over"] = simulate2(W, O, C, start=start, fx=fx, carry_loss=True, **base_kw)
            sc["H. Full Law 14,754: actual + div (D) + BRL + carry-over"] = simulate2(
                W, Or, Cr, start=start, div=Dv, div_tax=div_tax(tk, "qii"), fx=fx, carry_loss=True, **base_kw)
            sc["I. same as H with 30% on every dividend"] = simulate2(
                W, Or, Cr, start=start, div=Dv, div_tax=div_tax(tk, "30% on everything"), fx=fx, carry_loss=True, **base_kw)
            df = pd.DataFrame([row(k, s) for k, s in sc.items()]).set_index("scenario")
            base = df.iloc[0]
            df["Δ CAGR liq. vs A (p.p.)"] = (df["CAGR after tax liquidated"] - base["CAGR after tax liquidated"]) * 100
            h(f"{name} · {start.date()} → {C.index[-1].date()}")
            show = fmt(df.drop(columns="Δ CAGR liq. vs A (p.p.)"))
            show["Δ liq. vs A (p.p.)"] = df["Δ CAGR liq. vs A (p.p.)"].map("{:+.2f}".format)
            print(show.to_string())
            c_run = sc["C. B + 30% withheld on every dividend"].net
            yrs = (C.index[-1] - start).days / 365.25
            print(f"   dividends received (scenario C): gross {c_run.div_gross:,.0f} USD, withheld {c_run.div_withheld:,.0f} USD "
                  f"({c_run.div_withheld / c_run.equity.iloc[-1]:.2%} of final equity)")
            all_rows[name] = df["Δ CAGR liq. vs A (p.p.)"]
            # tax per year, USD × BRL (to see where the difference comes from)
            if key == "blend":
                ta = sc["A. project (adjusted, USD, no carry-over)"].net.taxes.set_index("year")
                tf = sc["F. A + tax computed in BRL (PTAX)"].net.taxes.set_index("year")
                fxy = fx.groupby(fx.index.year).last()
                t = pd.DataFrame({"realized gain USD": ta["realized"], "tax (USD) project rule": ta["tax"],
                                  "realized gain BRL": tf["realized"], "tax (USD) computed in BRL": tf["tax"],
                                  "PTAX year-end": fxy, "PTAX change in the year": fxy.pct_change()})
                print("\n   Blend 4, tax per year (USD × BRL):")
                print(t.round(2).to_string())
        h("Summary: effect in p.p. of CAGR after tax liquidated, relative to scenario A (project rule)")
        print(pd.DataFrame(all_rows).round(2).to_string())
        pd.DataFrame(all_rows).to_csv(OUT / "gap_brazil_summary.csv")

        # ------------------------------------------------------------------ whole shares
        h("Whole shares (MOC/LOC do not accept fractions): Blend 4, execution at the close, 2021-01-04 → today")
        spec = Spec(SPECS["blend"]["ids"])
        tk = sorted(spec.tickers())
        C, O = panels(tk)
        W = spec(C)
        tk2 = tk + ["QQQM", "SPYM"]
        Cr, Or, Dv, Lt = real_panels(tk2, C.index)
        st = pd.Timestamp("2021-01-04")
        print("share price on 01/04/2021 → today: " + " · ".join(
            f"{t} {Cr[t].loc[st] * Lt[t].loc[st]:.0f}→{Cr[t].iloc[-1]:.0f}" for t in ("QQQ", "QQQM", "SPY", "SPYM", "QLD", "SHY", "BIL")))
        rows = []
        dt = div_tax(tk2, "qii")
        for sub_lab, tmap in (("QQQ and SPY", None), ("QQQM and SPYM instead", {"QQQ": "QQQM", "SPY": "SPYM"})):
            ref = simulate2(W, Or, Cr, start=st, exec="close", div=Dv, div_tax=dt, initial=1e6, trade_map=tmap)
            ref_c = summary(ref)["cagr_net"]
            for cap in (5_000, 10_000, 25_000, 50_000, 100_000):
                s = simulate2(W, Or, Cr, start=st, exec="close", div=Dv, div_tax=dt, initial=cap, lots=Lt, trade_map=tmap)
                m = summary(s)
                cashw = s.net.weights["CASH"]
                rows.append({"assets": sub_lab, "initial capital": cap, "CAGR after tax": m["cagr_net"],
                             "fractional (ref.)": ref_c, "whole-share cost p.p.": (ref_c - m["cagr_net"]) * 100,
                             "mean cash": cashw.mean(), "cash p95": cashw.quantile(.95), "max DD": m["maxdd_net"]})
        ws = pd.DataFrame(rows)
        show = ws.copy().astype(object)
        for c in ("CAGR after tax", "fractional (ref.)", "mean cash", "cash p95", "max DD"):
            show[c] = ws[c].map("{:.2%}".format)
        show["whole-share cost p.p."] = ws["whole-share cost p.p."].map("{:+.2f}".format)
        print(show.to_string(index=False))
        ws.to_csv(OUT / "whole_shares.csv", index=False)

        h("Whole shares, long window (2012 → today), no asset swap, share prices rebuilt from the splits")
        rows = []
        st = pd.Timestamp("2012-01-03")
        for key in ("blend", "simple_sp500", "qld_ftlt"):
            spec = Spec(SPECS[key]["ids"])
            tk = sorted(spec.tickers())
            C, O = panels(tk)
            W = spec(C)
            Cr, Or, Dv, Lt = real_panels(tk, C.index)
            dt = div_tax(tk, "qii")
            ref = summary(simulate2(W, Or, Cr, start=st, exec="close", div=Dv, div_tax=dt, initial=1e6))["cagr_net"]
            for cap in (10_000, 25_000, 100_000):
                s = simulate2(W, Or, Cr, start=st, exec="close", div=Dv, div_tax=dt, initial=cap, lots=Lt)
                rows.append({"strategy": SPECS[key]["name"][:22], "initial capital": cap, "CAGR after tax": summary(s)["cagr_net"],
                             "fractional": ref, "cost p.p.": (ref - summary(s)["cagr_net"]) * 100,
                             "mean cash": s.net.weights["CASH"].mean()})
        w2 = pd.DataFrame(rows)
        show = w2.copy().astype(object)
        for c in ("CAGR after tax", "fractional", "mean cash"):
            show[c] = w2[c].map("{:.2%}".format)
        show["cost p.p."] = w2["cost p.p."].map("{:+.2f}".format)
        print(show.to_string(index=False))
        print("(with equity growing ~20% p.a., the effect fades after the first years; what matters is the size")
        print(" of the account relative to the share price TODAY: see the 2021+ window above.)")
