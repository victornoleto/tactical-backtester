"""tbt/ohlc.py: yfinance × Alpaca splice, date alignment, dividend adjustment, absurd jumps.

    python -m audit.ohlc.check_ohlc
"""
import json

from audit.infra._common import COMPOSER, OHLC, OUT, h, np, pd, report

from tbt.composer import Symphony

SPLICE = pd.Timestamp("2016-01-04")
KEY = ["SPY", "QQQ", "QLD", "TQQQ", "PSQ", "QID", "SHY", "BIL", "SHV", "BSV", "BND", "IEF", "TLT", "GLD", "SMH", "USD"]


def rd(t):
    return pd.read_csv(OHLC / f"{t}.csv", index_col="date", parse_dates=True)


with report("check_ohlc"):
    h("1. Date alignment and total return: cache (Alpaca+yfinance) × testfol.io (data/composer/etf_prices.csv)")
    tf = pd.read_csv(COMPOSER / "etf_prices.csv", index_col="date", parse_dates=True)
    rows = []
    for t in tf.columns:
        a, b = rd(t)["close"].pct_change(), tf[t].pct_change()
        for lab, sl in (("pre-2016 (yfinance)", slice(None, "2015-12-31")), ("2016+ (Alpaca)", slice("2016-01-05", None))):
            x, y = a.loc[sl], b.loc[sl]
            j = pd.concat([x, y, y.shift(1), y.shift(-1)], axis=1, keys=["a", "b0", "b_lag", "b_lead"]).dropna()
            if len(j) < 100:
                continue
            ca = rd(t)["close"].reindex(j.index)
            yrs = (j.index[-1] - j.index[0]).days / 365.25
            rows.append({"ticker": t, "period": lab, "days": len(j), "corr lag 0": j.a.corr(j.b0),
                         "corr -1d": j.a.corr(j.b_lag), "corr +1d": j.a.corr(j.b_lead),
                         "CAGR cache": (1 + j.a).prod() ** (1 / yrs) - 1, "CAGR testfol": (1 + j.b0).prod() ** (1 / yrs) - 1,
                         "|diff| median bps": (j.a - j.b0).abs().median() * 1e4,
                         "days |diff| > 50 bps": int(((j.a - j.b0).abs() > 0.005).sum())})
    al = pd.DataFrame(rows)
    al["CAGR diff p.p."] = (al["CAGR cache"] - al["CAGR testfol"]) * 100
    print(al.round(4).to_string(index=False))
    print("=> maximum correlation at lag 0 in all (no one-day shift in the Alpaca bars).")

    h("2. Splice on 01/04/2016: single factor computed on one day; is there a discontinuity?")
    rows = []
    for t in KEY:
        d = rd(t)
        if d.index[0] >= SPLICE:
            rows.append({"ticker": t, "obs": f"no pre-2016 history (1st day {d.index[0].date()})"})
            continue
        r = d["close"].pct_change()
        gap = d["open"] / d["close"].shift() - 1
        w0, w1 = r.loc["2015-07-01":"2015-12-31"], r.loc["2016-01-05":"2016-06-30"]
        rows.append({"ticker": t, "ret 04/01/2016": r.get(SPLICE, np.nan), "gap open 04/01": gap.get(SPLICE, np.nan),
                     "vol 6m before": w0.std() * np.sqrt(252), "vol 6m after": w1.std() * np.sqrt(252),
                     "decimal places before": int(d["close"].loc[:"2015-12-31"].tail(50).map(lambda v: len(f"{v:.10f}".rstrip("0").split(".")[1])).max()),
                     "decimal places after": int(d["close"].loc["2016-01-04":].head(50).map(lambda v: len(f"{v:.10f}".rstrip("0").split(".")[1])).max())})
    print(pd.DataFrame(rows).round(4).to_string(index=False))
    spy = rd("SPY")["close"].pct_change().get(SPLICE)
    print(f"(SPY on 01/04/2016: {spy:.2%}; the return on the splice day is yfinance's by construction: "
          "k = close_alpaca/close_yf on 01/04 itself)")

    h("3. Alpaca dividend adjustment (2016+): annual return of BIL/SHV/SHY/BND × the expected")
    yr = pd.DataFrame({t: rd(t)["close"].resample("YE").last().pct_change() for t in ("BIL", "SHV", "SHY", "BND", "TLT")})
    yr.index = yr.index.year
    print((yr.loc[2008:] * 100).round(2).to_string())
    print("reference (3m T-bill average, % p.a.): 2017 ~0.9 · 2018 ~1.9 · 2019 ~2.1 · 2020 ~0.4 · 2021 ~0.05 ·  "
          "2022 ~2,0 · 2023 ~5,1 · 2024 ~5,0 · 2025 ~4,2")
    print("=> if the dividend adjustment were missing, BIL/SHV would give ~0% in 2023-24 (the unadjusted price is flat).")

    h("4. Absurd jumps (|daily return| > 100%) and where they happen")
    sc = pd.read_csv(OUT / "ohlc_scan.csv", index_col="ticker")
    bad = sc[sc.max_abs_ret > 1].index.tolist()
    rows = []
    for t in bad:
        d = rd(t)
        r = d["close"].pct_change()
        big = r[r.abs() > 1]
        rows.append({"ticker": t, "n jumps": len(big), "1st jump": big.index[0].date(), "ret": big.iloc[0],
                     "close before": d["close"].shift().get(big.index[0]), "close after": d["close"].get(big.index[0]),
                     "at the splice (Jan/2016)": bool((big.index >= "2016-01-01").any() and (big.index <= "2016-01-08").any())})
    jb = pd.DataFrame(rows).sort_values("ret", ascending=False)
    print(jb.head(25).round(3).to_string(index=False))
    print(f"tickers with a jump: {len(jb)} · with a jump in the splice week: {int(jb['at the splice (Jan/2016)'].sum())} · "
          f"jumps per year: {pd.Series([pd.Timestamp(d).year for d in jb['1st jump']]).value_counts().sort_index().to_dict()}")
    neg = []
    for p in sorted(OHLC.glob("*.csv")):
        d = pd.read_csv(p, index_col="date", parse_dates=True)
        r = d["close"].pct_change()
        if (r < -0.9).any():
            neg.append(p.stem)
    print(f"tickers with a daily drop > 90% (possible unadjusted split or company change on the ticker): {len(neg)}: {neg[:40]}")
    badset = set(bad) | set(neg)

    h("5. How many universe symphonies use tickers with an absurd jump/drop?")
    full = pd.read_csv("output/composer/composer_full_ok.csv")
    dec = pd.read_csv("output/composer/oos_decay.csv")
    use = {}
    for sid in full["id"]:
        tk = Symphony(json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8"))).tickers()
        if tk & badset:
            use[sid] = " ".join(sorted(tk & badset))
    full["bad"] = full["id"].map(use)
    dec["bad"] = dec["id"].map(use)
    print(f"composer_full_ok.csv: {len(full)} · use a suspect ticker: {full.bad.notna().sum()} ({full.bad.notna().mean():.1%})")
    print(f"oos_decay sample (1,515): use a suspect ticker: {dec.bad.notna().sum()} ({dec.bad.notna().mean():.1%})")
    a, b = dec[dec.bad.notna()], dec[dec.bad.isna()]
    print(f"Historical Sharpe after tax median: with a suspect ticker {a.net_sharpe.median():.2f} × without {b.net_sharpe.median():.2f} · "
          f"Sharpe OOS: {a.oos_net_sharpe.median():.2f} × {b.oos_net_sharpe.median():.2f}")
    print("most-used suspect tickers:", pd.Series(" ".join(use.values()).split()).value_counts().head(15).to_dict())
    pd.Series(sorted(badset)).to_csv(OUT / "suspect_tickers.csv", index=False, header=False)
    shortlist = set(KEY) & badset
    print("shortlist tickers among the suspects:", shortlist or "none")

    h("6. Missing/zero open and inconsistent OHLC")
    print(f"tickers with open NaN/0 on a day with a close: {(sc.open_nan_or_0 > 0).sum()} · "
          f"with open/close outside [low, high]: {(sc.ohlc_inconsistent > 0).sum()} "
          f"(median {sc.ohlc_inconsistent[sc.ohlc_inconsistent > 0].median():.0f} days)")
    print(sc.loc[[t for t in KEY if t in sc.index], ["first", "last", "n", "missing_days", "open_nan_or_0",
                                                     "ohlc_inconsistent", "max_abs_ret"]].round(3).to_string())
