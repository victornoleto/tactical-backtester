"""tbt/sim.py with NaN/zero price + sweep for gaps across the 1,845 cached tickers.

    python -m audit.sim.check_sim_nan
"""
import json

from audit.infra._common import COMPOSER, OHLC, OUT, h, np, pd, report

from tbt.composer import Symphony
from tbt.sim import simulate
from audit.infra.sim2 import simulate2

with report("check_sim_nan"):
    h("1. Toy case: NaN close on a day when the position is open")
    idx = pd.bdate_range("2021-03-01", periods=6)
    c = pd.DataFrame({"A": [100, 101, np.nan, 103, 104, 105.0]}, index=idx)
    w = pd.DataFrame({"A": 1.0}, index=idx)
    r = simulate(w, c, c, exec="close", cost_bps=0, tax_rate=0)
    print("close :", c["A"].tolist())
    print("equity:", r.gross.equity.round(1).tolist())
    print("stats :", {k: round(v, 3) for k, v in r.stats("gross").items() if k in ("cagr", "max_dd", "vol", "sharpe")})
    r2 = simulate2(w, c, c, exec="close", cost_bps=0, tax_rate=0, ffill_px=True)
    print("with ffill_px (proposed fix):", r2.gross.equity.round(1).tolist())
    assert r.gross.equity.iloc[2] == 0.0
    print("=> tbt/sim.py:174-175 uses nan_to_num(close): the position is worth ZERO on the day with no price (DD of -100%).")

    h("2. Gaps in the cached data (reference calendar: SPY)")
    spy = pd.read_csv(OHLC / "SPY.csv", index_col="date", parse_dates=True)
    cal = spy.index
    rows = []
    for p in sorted(OHLC.glob("*.csv")):
        d = pd.read_csv(p, index_col="date", parse_dates=True)
        if d.empty:
            rows.append({"ticker": p.stem, "n": 0})
            continue
        span = cal[(cal >= d.index[0]) & (cal <= d.index[-1])]
        cl = d["close"].reindex(span)
        op = d["open"].reindex(span)
        ret = d["close"].pct_change()
        rows.append({"ticker": p.stem, "n": len(d), "first": d.index[0].date(), "last": d.index[-1].date(),
                     "missing_days": int(cl.isna().sum()), "open_nan_or_0": int(((op.isna()) | (op <= 0)).sum() - cl.isna().sum()),
                     "extra_days": int(len(d.index.difference(cal))), "dup_dates": int(d.index.duplicated().sum()),
                     "ohlc_inconsistent": int(((d["open"] > d["high"] * 1.0001) | (d["open"] < d["low"] * 0.9999) |
                                             (d["close"] > d["high"] * 1.0001) | (d["close"] < d["low"] * 0.9999)).sum()),
                     "max_abs_ret": float(ret.abs().max()), "ended_early": bool(d.index[-1] < cal[-1])})
    sc = pd.DataFrame(rows).set_index("ticker")
    sc.to_csv(OUT / "ohlc_scan.csv")
    print(f"tickers: {len(sc)} · with days missing in the middle: {(sc.missing_days > 0).sum()} "
          f"(median {sc.missing_days[sc.missing_days > 0].median():.0f}, max {sc.missing_days.max()}) ·  "
          f"end before {cal[-1].date()}:  {int(sc.ended_early.sum())} · duplicate dates: {(sc.dup_dates > 0).sum()} · "
          f"dates outside the SPY calendar: {(sc.extra_days > 0).sum()}")
    print("largest gaps:")
    print(sc.sort_values("missing_days", ascending=False).head(12)[["first", "last", "n", "missing_days", "ended_early"]].to_string())
    print("end early (sample):")
    print(sc[sc.ended_early].sort_values("last").head(12)[["first", "last", "n"]].to_string())
    print(f"|daily return| > 100%: {(sc.max_abs_ret > 1).sum()} tickers; examples:")
    print(sc.sort_values("max_abs_ret", ascending=False).head(10)[["first", "last", "max_abs_ret"]].round(2).to_string())

    h("3. How many successfully evaluated symphonies use tickers with gaps or that end early?")
    full = pd.read_csv("output/composer/composer_screen_full.csv")
    ok = full[full["error"].isna()] if "error" in full else full
    bad_hole = set(sc.index[sc.missing_days > 0])
    bad_end = set(sc.index[sc.ended_early])
    hit = []
    for sid in ok["id"]:
        try:
            tk = Symphony(json.load(open(COMPOSER / f"{sid}_symphony.json", encoding="utf-8"))).tickers()
        except Exception:  # noqa: BLE001
            continue
        a, b = tk & bad_hole, tk & bad_end
        if a or b:
            hit.append({"id": sid, "hole": " ".join(sorted(a)), "ended": " ".join(sorted(b))})
    hit = pd.DataFrame(hit)
    print(f"successfully evaluated: {len(ok)} · use a ticker with gaps: {(hit.hole != '').sum() if len(hit) else 0} · "
          f"use a ticker that ends early: {(hit.ended != '').sum() if len(hit) else 0}")
    hit.to_csv(OUT / "symphonies_with_gaps.csv", index=False)
    m = ok.merge(hit, on="id", how="left")
    aff = m[m["hole"].notna()]
    print(f"max DD (open, gross) worse than -95%: affected {(aff.open_maxdd < -0.95).mean():.1%} (n={len(aff)}) · "
          f"not affected {(m[m.hole.isna()].open_maxdd < -0.95).mean():.1%} (n={m.hole.isna().sum()})")

    h("4. Measured impact: re-simulation of the affected ones with and without the fix (NaN close -> last price)")
    from audit.infra._common import panels
    res = []
    for _, r0 in aff.head(400).iterrows():
        try:
            sym = Symphony(json.load(open(COMPOSER / f"{r0['id']}_symphony.json", encoding="utf-8")))
            C, O = panels(sym.tickers())
            nan_after = int(C.isna().sum().sum())
            if nan_after == 0:
                continue
            W = sym.weights(C)
            st = max(C.index[260], pd.Timestamp("2012-01-03"))
            a = simulate2(W, O, C, start=st, exec="next_open", with_net=False)
            b = simulate2(W, O, C, start=st, exec="next_open", with_net=False, ffill_px=True)
            held_nan = float(((W.loc[st:] > 0) & C.loc[st:].isna()).any(axis=1).mean())
            sa, sb = a.stats("gross"), b.stats("gross")
            res.append({"id": r0["id"], "name": str(r0["name"])[:32], "NaN in panel": nan_after,
                        "days with position in NaN": held_nan, "sharpe": sa["sharpe"], "sharpe_fix": sb["sharpe"],
                        "maxdd": sa["max_dd"], "maxdd_fix": sb["max_dd"], "cagr": sa["cagr"], "cagr_fix": sb["cagr"]})
        except Exception as e:  # noqa: BLE001
            res.append({"id": r0["id"], "name": f"ERROR {type(e).__name__}"})
    res = pd.DataFrame(res)
    res.to_csv(OUT / "nan_impact.csv", index=False)
    if len(res) and "sharpe" in res:
        ch = res.dropna(subset=["sharpe"])
        moved = ch[(ch.sharpe - ch.sharpe_fix).abs() > 0.02]
        print(f"re-simulated with NaN after the common start: {len(ch)} · with an open position on a NaN day: "
              f"{(ch['days with position in NaN'] > 0).sum()} · Sharpe changes > 0.02: {len(moved)}")
        print(moved.sort_values("maxdd").head(25).round(3).to_string(index=False))
