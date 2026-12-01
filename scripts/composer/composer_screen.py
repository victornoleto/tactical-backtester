"""Screening of the public Composer symphonies for manual execution (close → open) after tax.

    python -m scripts.composer.composer_screen eval      # evaluates all the candidates (data/composer/candidates.json)
    python -m scripts.composer.composer_screen validate  # downloads the official backtest of the top N and measures the reproduction
    python -m scripts.composer.composer_screen report    # HTML ranking + individual reports for the top 5
    python -m scripts.composer.composer_screen eval --universe all     # whole catalog (+ daily returns)
    python -m scripts.composer.composer_screen report_full

The comparable metrics use a common window (--common-start, default 2012-01-03 → today).
"OOS" = period after the symphony's last edit (last_semantic_update_at), the only one
truly out of the author's sample. "IS" = from the common window until the eve of that edit.

After the audit (reports/audit.md):
  - indicators with the full history of each ticker (the panel is only cut afterwards);
  - each symphony's rebalancing band is respected (`rebalance: none` + corridor) and the
    periodic ones rebalance on the 1st trading day of the period;
  - each comparison with QQQ comes out on both bases: gross × gross and liquidated after tax × liquidated after tax;
  - the screening score NO LONGER uses the OOS Sharpe (use --score-oos to reproduce the old choice);
  - symphonies that use tickers with suspect data are flagged in `data_suspect`.
"""
from __future__ import annotations

import argparse
import json
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from tbt.composer import Symphony, composer_backtest_frames, fetch_backtest, scan_nodes
from tbt.ohlc import CACHE, load_ohlc, load_panels, panel, suspect_tickers
from tbt.sim import simulate
from tbt.simreport import save_sim_report, t_html

D = Path("data/composer")
OUT = Path("output/composer")
CORE = set("SPY QQQ VOO IVV SSO UPRO SPXL QLD TQQQ SH SDS SPXU SPXS PSQ QID SQQQ TLT IEF SHY BIL SHV BSV "
           "TMF TMV TBT UBT TBF TYO GLD IAU UGL UUP USDU BND AGG".split())
UNSUPPORTED: set = set()
TAX = 0.15


def _catalog() -> dict:
    return {h["symphony_id"]: h for h in json.load(open(D / "catalog.json", encoding="utf-8"))}


@lru_cache(maxsize=1)
def _known_fails() -> frozenset:
    p = Path("data/ohlc_fails.json")
    return frozenset(t for t, _ in json.load(open(p))) if p.exists() else frozenset()


@lru_cache(maxsize=1)
def _suspect() -> frozenset:
    return frozenset(suspect_tickers())


@lru_cache(maxsize=1)
def _qqq() -> pd.Series:
    return load_ohlc(["QQQ"], verbose=False)["QQQ"]["close"]


def bh_window(q: pd.Series, a, b=None) -> dict:
    """Buy & hold over a window: Sharpe, CAGR, CAGR liquidated after tax and max DD."""
    s = q.loc[a:b]
    r = s.pct_change().dropna()
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    tot = s.iloc[-1] / s.iloc[0]
    return {"sharpe": r.mean() / r.std() * np.sqrt(252), "cagr": tot ** (1 / yrs) - 1,
            "cagr_liq": (tot - TAX * max(tot - 1, 0.0)) ** (1 / yrs) - 1, "maxdd": (s / s.cummax() - 1).min()}


def _sh(eq: pd.Series) -> float:
    r = eq.pct_change().to_numpy()[1:]
    r = r[np.isfinite(r)]
    sd = r.std(ddof=1) if len(r) > 2 else 0
    return float(r.mean() / sd * np.sqrt(252)) if sd > 0 else np.nan


def _prep(sid: str):
    """(symphony, close, open, weights): weights computed on the full history of each ticker and panels
    cut at the first day on which all exist."""
    sym = Symphony.load(D / f"{sid}_symphony.json")
    Cf, Of, first = load_panels(sym.tickers())
    W = sym.weights(Cf).loc[first:]
    return sym, Cf.loc[first:], Of.loc[first:], W


def evaluate(args) -> dict:
    sid, tier, common_start, oos_start, cost, keep_ret = args
    row = {"id": sid, "tier": tier}
    try:
        tree = json.load(open(D / f"{sid}_symphony.json", encoding="utf-8"))
        steps, _ = scan_nodes(tree)
        if steps & UNSUPPORTED:
            return {**row, "error": "unsupported node: " + ",".join(steps & UNSUPPORTED)}
        miss = [t for t in Symphony(tree).tickers() if not (CACHE / f"{t}.csv").exists() and t in _known_fails()]
        if miss:
            return {**row, "error": "ticker without data: " + " ".join(sorted(miss))[:80]}
        sym, C, O, W = _prep(sid)
        if len(C) < 260 + 4 * 252:  # at least ~4 years of evaluation
            return {**row, "error": "short history"}
        start = max(C.index[260], pd.Timestamp(common_start))
        row.update(name=sym.name, start=start.date(), n_if=len(sym.if_nodes()),
                   rebalance=tree.get("rebalance"), corridor=sym.corridor(),
                   tickers=" ".join(sorted(t for t in W.columns if (W[t] > 0).any())),
                   data_suspect=" ".join(sorted(sym.tickers() & _suspect())))
        kc, ko = sym.sim_kwargs("close", C.index), sym.sim_kwargs("next_open", C.index)
        sc = simulate(W, O, C, start=start, exec="close", cost_bps=cost, tax_rate=TAX, **kc)
        so = simulate(W, O, C, start=start, exec="next_open", cost_bps=cost, tax_rate=TAX, **ko)
        g_c, g_o, n_o = sc.stats("gross"), so.stats("gross"), so.stats("net")
        n_c = sc.stats("net")
        q = _qqq()
        qw = bh_window(q, start)
        yrs = (C.index[-1] - start).days / 365.25
        row.update(years=yrs, qqq_cagr=qw["cagr"], qqq_cagr_liq=qw["cagr_liq"], qqq_sharpe=qw["sharpe"],
                   qqq_maxdd=qw["maxdd"],
                   closenet_cagr=n_c["cagr"], closenet_cagr_liq=n_c["cagr_liq"], closenet_sharpe=n_c["sharpe"],
                   closenet_sortino=n_c["sortino"], closenet_calmar=n_c["calmar"], close_maxdd=g_c["max_dd"],
                   close_rot=g_c["rotations_yr"])
        row.update(
            close_cagr=g_c["cagr"], close_sharpe=g_c["sharpe"],
            open_cagr=g_o["cagr"], open_sharpe=g_o["sharpe"], open_maxdd=g_o["max_dd"],
            net_cagr=n_o["cagr"], net_sharpe=n_o["sharpe"], net_sortino=n_o["sortino"], net_calmar=n_o["calmar"],
            net_maxdd=n_o["max_dd"], net_worst_year=n_o["worst_year"], net_cagr_liq=n_o["cagr_liq"],
            rotations_yr=g_o["rotations_yr"], orders_yr=g_o["orders_yr"], vol=g_o["vol"],
        )
        if oos_start is not None:
            oos = pd.Timestamp(oos_start)
            g = so.gross.equity
            row.update(oos_start=oos.date(), is_days=int((g.index < oos).sum()), oos_days=int((g.index >= oos).sum()))
            if row["is_days"] > 250:        # before the edit: the author's in-sample
                end = oos - pd.Timedelta(days=1)
                s1 = simulate(W, O, C, start=start, end=end, exec="next_open", cost_bps=cost, tax_rate=TAX, **ko)
                g1, n1, q1 = s1.stats("gross"), s1.stats("net"), bh_window(q, start, end)
                row.update(is_gross_sharpe=_sh(s1.gross.equity), is_net_sharpe=_sh(s1.net.equity),
                           is_gross_cagr=g1["cagr"], is_cagr_liq=n1["cagr_liq"],
                           q_is_sharpe=q1["sharpe"], q_is_cagr=q1["cagr"], q_is_cagr_liq=q1["cagr_liq"])
            if oos < C.index[-60]:          # after the edit: out of the author's sample
                a = max(start, oos)
                s2 = simulate(W, O, C, start=a, exec="next_open", cost_bps=cost, tax_rate=TAX, **ko)
                g2, n2, q2 = s2.stats("gross"), s2.stats("net"), bh_window(q, a)
                row.update(oos_net_cagr=n2["cagr"], oos_net_sharpe=n2["sharpe"], oos_net_maxdd=n2["max_dd"],
                           oos_gross_sharpe=_sh(s2.gross.equity), oos_gross_cagr=g2["cagr"],
                           oos_cagr_liq=n2["cagr_liq"], oos_gross_maxdd=g2["max_dd"], oos_vol=g2["vol"],
                           q_oos_sharpe=q2["sharpe"], q_oos_cagr=q2["cagr"], q_oos_cagr_liq=q2["cagr_liq"],
                           q_oos_maxdd=q2["maxdd"])
        if keep_ret:
            r = so.gross.equity.pct_change()
            row["_ret"] = (r.index.asi8, r.to_numpy(np.float32))
        return row
    except Exception as e:  # noqa: BLE001
        tb = traceback.extract_tb(e.__traceback__)[-1]
        return {**row, "error": f"{type(e).__name__}: {str(e)[:120]} [{Path(tb.filename).name}:{tb.lineno}]"}


def _download_missing(sids):
    """Downloads, in the main process, the tickers that are not yet in the cache; the ones that fail go into
    data/ohlc_fails.json and are not tried again."""
    need = set()
    for sid in sids:
        try:
            need |= Symphony.load(D / f"{sid}_symphony.json").tickers()
        except Exception:  # noqa: BLE001
            pass
    todo = sorted(t for t in need if isinstance(t, str) and not (CACHE / f"{t}.csv").exists() and t not in _known_fails())
    if not todo:
        return
    p = Path("data/ohlc_fails.json")
    fails = json.load(open(p)) if p.exists() else []
    for t in todo:
        try:
            load_ohlc([t], verbose=False)
        except Exception as e:  # noqa: BLE001
            fails.append([t, str(e)[:60]])
    json.dump(fails, open(p, "w"))
    print(f"new tickers: {len(todo)} · downloaded {sum((CACHE / f'{t}.csv').exists() for t in todo)}")


def cmd_eval(a):
    cat = _catalog()
    full = a.universe == "all"
    if full:
        cands = [(h["symphony_id"], 0) for h in cat.values()
                 if (D / f"{h['symphony_id']}_symphony.json").exists() and (h.get("node_count") or 0) <= a.max_nodes]
    else:
        cands = json.load(open(D / "candidates.json"))
    jobs = []
    for sid, tier in cands:
        ts = cat[sid].get("last_semantic_update_at")
        oos = pd.Timestamp(ts, unit="ms").normalize() if ts else None
        jobs.append((sid, tier, a.common_start, oos, a.cost, full))
    t0 = time.time()
    _download_missing([j[0] for j in jobs])
    _known_fails.cache_clear()
    with ProcessPoolExecutor(a.jobs) as ex:
        rows = list(ex.map(evaluate, jobs, chunksize=4))
    if full:    # gross daily returns (close→open) of all of them, for the Reality Check (scripts/composer/oos_decay.py)
        cal = load_ohlc(["SPY"], verbose=False)["SPY"].loc[a.common_start:].index
        M = np.full((len(cal), len(rows)), np.nan, np.float32)
        pos = pd.Series(np.arange(len(cal)), index=cal.asi8)
        for j, r in enumerate(rows):
            ret = r.pop("_ret", None)
            if ret is not None:
                ix = pos.reindex(ret[0])
                m = ix.notna().to_numpy()
                M[ix[m].astype(int).to_numpy(), j] = ret[1][m]
        np.savez_compressed(OUT / "universe_returns.npz", R=M, dates=cal.values.astype("datetime64[ns]"),
                            ids=np.array([r["id"] for r in rows]))
    df = pd.DataFrame(rows)
    df["catalog_name"] = df["id"].map(lambda s: cat[s]["name"])
    df["nodes"] = df["id"].map(lambda s: cat[s].get("node_count"))
    df["catalog_oos_sharpe"] = df["id"].map(lambda s: (cat[s].get("stats") or {}).get("sharpe_ratio"))
    df.to_csv(OUT / ("composer_screen_full.csv" if full else "composer_screen_all.csv"), index=False)
    ok = df[df.get("error").isna()] if "error" in df else df
    print(f"{len(df)} evaluated in {time.time() - t0:.0f}s · ok {len(ok)} · errors {len(df) - len(ok)}")
    if "error" in df:
        print(df["error"].dropna().str.slice(0, 40).value_counts().head(10).to_string())


def _ranked(a) -> pd.DataFrame:
    df = pd.read_csv(OUT / "composer_screen_all.csv")
    df = df[df["error"].isna()] if "error" in df else df
    full = pd.to_datetime(df["start"]) <= pd.Timestamp(a.common_start) + pd.Timedelta(days=10)
    df = df.assign(full_window=full & (df["n_if"] > 0) & (df["net_maxdd"] >= -a.max_dd))  # n_if == 0 is buy & hold, not a strategy
    # removes duplicates (identical remixes)
    df = df.drop_duplicates(subset=["net_cagr", "net_sharpe", "rotations_yr"])
    # Score = mean of the ranks (higher is better) of net Sharpe, Sortino and Calmar. The OOS Sharpe was
    # left out: including it makes the "out of sample" period enter the choice (it was the default until the audit).
    keys = ["net_sharpe", "net_sortino", "net_calmar"] + (["oos_net_sharpe"] if a.score_oos else [])
    r = pd.concat([df[k].rank(pct=True) for k in keys], axis=1).mean(axis=1)
    return df.assign(score=r).sort_values(["full_window", "score"], ascending=False)


def cmd_validate(a):
    df = _ranked(a)
    top = df[df.full_window].head(a.top)
    res = {}
    for sid in top["id"]:
        p = D / f"{sid}_backtest.json"
        if not p.exists():
            if a.cached_only:
                continue
            for attempt in range(6):
                try:
                    p = fetch_backtest(sid, end=a.end)
                    break
                except Exception as e:  # noqa: BLE001
                    if "429" in str(e):
                        time.sleep(20 * (attempt + 1))
                        continue
                    print(sid, "failed:", e)
                    p = None
                    break
            else:
                p = None
            time.sleep(3)
        if p is None:
            continue
        try:
            sym, C, O, W = _prep(sid)
            _, cw = composer_backtest_frames(p)
            cw = cw.drop(columns=[c for c in cw if c.startswith("$")])
            common_idx = cw.index.intersection(W.index)
            l1 = (W.reindex(columns=cw.columns, fill_value=0).loc[common_idx] - cw.loc[common_idx]).abs().sum(axis=1)
            res[sid] = float((l1 < 0.05).mean())
            print(f"{sid} {sym.name[:40]:40s} reproduction {res[sid]:.1%} ({len(common_idx)} days)")
        except Exception as e:  # noqa: BLE001
            print(sid, "validation error:", e)
    json.dump(res, open(OUT / "composer_screen_validation.json", "w"), indent=1)


def cmd_report(a):
    df = _ranked(a)
    val_p = OUT / "composer_screen_validation.json"
    val = json.load(open(val_p)) if val_p.exists() else {}
    df["reproduction"] = df["id"].map(val)
    top = df[df.full_window].head(a.top).copy()
    show = pd.DataFrame({
        "symphony": [f'<a href="https://app.composer.trade/symphony/{i}/details?tab=backtest">{n}</a>'
                     for i, n in zip(top["id"], top["name"])],
        "tier": top["tier"].map({1: "SPY/QQQ+hedge", 2: "extended"}),
        "conds": top["n_if"], "tickers": top["tickers"],
        "CAGR close": top["close_cagr"].map("{:.1%}".format),
        "CAGR open": top["open_cagr"].map("{:.1%}".format),
        "CAGR open after tax (liq.)": top["net_cagr_liq"].map("{:.1%}".format),
        "Sharpe after tax": top["net_sharpe"].map("{:.2f}".format),
        "Sortino after tax": top["net_sortino"].map("{:.2f}".format),
        "Calmar after tax": top["net_calmar"].map("{:.2f}".format),
        "Max DD": top["net_maxdd"].map("{:.1%}".format),
        "OOS since": top["oos_start"], "OOS CAGR after tax (liq.)": top["oos_cagr_liq"].map("{:.1%}".format),
        "QQQ in the OOS (liq.)": top["q_oos_cagr_liq"].map("{:.1%}".format),
        "OOS Sharpe": top["oos_gross_sharpe"].map("{:.2f}".format),
        "QQQ Sharpe in the OOS": top["q_oos_sharpe"].map("{:.2f}".format),
        "turns/year": top["rotations_yr"].map("{:.0f}".format),
        "reproduction": top["reproduction"].map(lambda v: "" if pd.isna(v) else f"{v:.1%}"),
    })
    # references on the same window
    ref_rows = []
    for t in ("SPY", "QQQ", "QLD", "TQQQ"):
        data = load_ohlc([t], verbose=False)
        C, O = panel(data, "close"), panel(data, "open")
        s = simulate(pd.DataFrame({t: 1.0}, index=C.index), O, C, start=a.common_start, exec="close", cost_bps=0)
        n = s.stats("net")
        ref_rows.append({"B&H": t, "CAGR": f"{n['cagr']:.1%}", "CAGR after tax (liquidated)": f"{n['cagr_liq']:.1%}",
                         "Sharpe": f"{n['sharpe']:.2f}", "Sortino": f"{n['sortino']:.2f}",
                         "Calmar": f"{n['calmar']:.2f}", "Max DD": f"{n['max_dd']:.1%}"})
    ref = pd.DataFrame(ref_rows)
    print(ref.to_string(index=False))
    print(top[["id", "name", "tier", "n_if", "close_cagr", "open_cagr", "net_cagr_liq", "net_sharpe", "net_sortino",
               "net_calmar", "net_maxdd", "oos_gross_sharpe", "q_oos_sharpe", "rotations_yr", "reproduction"]].round(3).to_string(index=False))

    # individual reports for the top 5 (with reproduction >= 95% when validated)
    links = []
    for _, r in top.head(a.detail).iterrows():
        sym, C, O, W = _prep(r["id"])
        sims = [simulate(W, O, C, start=a.common_start, exec="next_open", cost_bps=a.cost,
                         name=f"{sym.name} (close→open)", **sym.sim_kwargs("next_open", C.index)),
                simulate(W, O, C, start=a.common_start, exec="close", cost_bps=a.cost,
                         name=f"{sym.name} (close, Composer)", **sym.sim_kwargs("close", C.index))]
        for t in ("QQQ", "SPY"):
            if t in C:
                sims.append(simulate(pd.DataFrame({t: 1.0}, index=C.index), O, C, start=a.common_start,
                                     exec="close", cost_bps=0, name=f"B&H {t}"))
        p = save_sim_report(sims, OUT / f"screen_{r['id']}.html", title=sym.name, main=0)
        sims[0].net.ledger.to_csv(OUT / f"screen_{r['id']}_orders.csv", index=False)
        links.append(f'<li><a href="{p.name}">{sym.name}</a></li>')

    score_txt = ("Score = mean of the percentiles of Sharpe, Sortino and Calmar after tax" +
                 (" + OOS Sharpe after tax (original choice; the OOS enters the selection)." if a.score_oos else
                  ". The OOS Sharpe is not in the score (until the audit it was; use --score-oos to see the old list)."))
    doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Composer screening</title>
<style>body{{background:#fcfcfb;color:#0b0b0b;font:14px/1.45 system-ui,sans-serif;padding:24px 16px;max-width:1500px;margin:auto}}
.wrap{{overflow-x:auto}} table.t{{border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:12.5px}}
.t th,.t td{{padding:5px 8px;border-bottom:1px solid #e6e5e0;text-align:right;white-space:nowrap}} .t td:first-child{{text-align:left}}
.t th{{color:#52514e}} .sub{{color:#52514e}} a{{color:#2a78d6}}</style></head><body>
<h1>Composer symphony screening: manual execution (signal at the close → order at the open) with 15% tax</h1>
<p class="sub">Common window {a.common_start} → today · cost {a.cost} bps · {len(df)} symphonies evaluated
(filter: OOS period ≥ 250 trading days; SPY/QQQ + leveraged + hedges with up to 150 nodes, or extended universe up to 60).
{score_txt}
"OOS" = after the symphony's last edit, with QQQ over the same window alongside. "CAGR after tax (liq.)" liquidates everything at the end.
"reproduction" = % of days with an allocation identical to Composer's official backtest.</p>
<h2>Reference (buy &amp; hold, same window)</h2>{t_html(ref, index=False)}
<h2>Top {a.top}</h2><div class="wrap">{show.to_html(classes="t", border=0, index=False, escape=False)}</div>
<h2>Detailed reports</h2><ul>{''.join(links)}</ul>
</body></html>"""
    (OUT / "composer_screen.html").write_text(doc, encoding="utf-8")
    top.to_csv(OUT / "composer_screen_top.csv", index=False)
    print("Report:", (OUT / "composer_screen.html").resolve())


def universe_ok(min_years: float = 5.0, drop_suspect: bool = True) -> pd.DataFrame:
    """Full universe successfully evaluated, with >= min_years, without duplicates and (by default) without the
    symphonies that use tickers with suspect data."""
    df = pd.read_csv(OUT / "composer_screen_full.csv")
    err = df["error"].notna() if "error" in df else pd.Series(False, index=df.index)
    ok = df[~err & df["closenet_sharpe"].notna()].copy()
    ok = ok[ok["years"] >= min_years]
    ok = ok.drop_duplicates(subset=["closenet_cagr", "closenet_sharpe", "close_rot"])
    if drop_suspect:
        ok = ok[ok["data_suspect"].fillna("") == ""]
    return ok


def cmd_report_full(a):
    """Full universe: ranking for automated execution (MOC at the close) and manual (open), after tax."""
    from tbt import robust as rb

    df = pd.read_csv(OUT / "composer_screen_full.csv")
    err = df["error"].notna() if "error" in df else pd.Series(False, index=df.index)
    all_ok = universe_ok(a.min_years, drop_suspect=False)
    ok = universe_ok(a.min_years)
    # left out of the ranking: fixed portfolios (no condition) and those that are almost always in cash (vol < 8%)
    all_ok = all_ok[(all_ok["vol"] >= 0.08) & (all_ok["n_if"] > 0)]
    ok = ok[(ok["vol"] >= 0.08) & (ok["n_if"] > 0)].copy()
    ok["excess_sharpe_close"] = ok["closenet_sharpe"] - ok["qqq_sharpe"]
    ok["excess_sharpe_open"] = ok["net_sharpe"] - ok["qqq_sharpe"]
    trials = ok["closenet_sharpe"].to_numpy()
    print(f"evaluated {len(df)} · errors {int(err.sum())} · with >= {a.min_years} years, without duplicates, with a condition and "
          f"vol >= 8%: {len(all_ok)} · without suspect data {len(ok)}")
    if err.any():
        print(df.loc[err, "error"].str.slice(0, 22).value_counts().head(6).to_string())
    print("fraction that beats QQQ over the whole window (the authors' in-sample):")
    print(f"  Sharpe after tax × pre-tax QQQ (old basis): close {(ok.excess_sharpe_close > 0).mean():.1%} · "
          f"open {(ok.excess_sharpe_open > 0).mean():.1%}")
    print(f"  gross Sharpe × gross QQQ: close {(ok.close_sharpe > ok.qqq_sharpe).mean():.1%} · "
          f"open {(ok.open_sharpe > ok.qqq_sharpe).mean():.1%}")
    print(f"  CAGR liquidated after tax × liquidated after-tax QQQ: close {(ok.closenet_cagr_liq > ok.qqq_cagr_liq).mean():.1%} · "
          f"open {(ok.net_cagr_liq > ok.qqq_cagr_liq).mean():.1%}")
    rows = []
    for col in ("closenet_sharpe", "net_sharpe"):
        top = ok.sort_values(col, ascending=False).head(a.top)
        for _, r in top.iterrows():
            rows.append((col, r["id"]))
    # DSR of the best ones (re-simulates to obtain the daily series)
    dsr = {}
    for sid in dict.fromkeys(i for _, i in rows):
        try:
            sym, C, O, W = _prep(sid)
            r0 = ok.set_index("id").loc[sid]
            st = pd.Timestamp(r0["start"])
            sc = simulate(W, O, C, start=st, exec="close", cost_bps=a.cost, **sym.sim_kwargs("close", C.index))
            rr = sc.net.equity.pct_change().dropna()
            dsr[sid] = rb.deflated_sharpe(rr, n_trials=len(trials), trial_sharpes_annual=trials)["DSR"]
        except Exception as e:  # noqa: BLE001
            dsr[sid] = np.nan
            print("dsr failed", sid, e)
    ok["DSR"] = ok["id"].map(dsr)
    cols = ["id", "name", "start", "years", "n_if", "tickers", "closenet_cagr", "closenet_sharpe", "closenet_sortino",
            "close_maxdd", "close_rot", "net_cagr", "net_sharpe", "open_maxdd", "qqq_cagr", "qqq_sharpe",
            "oos_start", "oos_gross_sharpe", "q_oos_sharpe", "DSR"]
    top_c = ok.sort_values("closenet_sharpe", ascending=False).head(a.top)[cols]
    top_o = ok.sort_values("net_sharpe", ascending=False).head(a.top)[cols]
    top_c.to_csv(OUT / "composer_full_top_close.csv", index=False)
    top_o.to_csv(OUT / "composer_full_top_open.csv", index=False)
    pd.set_option("display.width", 300)
    pd.set_option("display.max_colwidth", 30)
    print()
    print("TOP by Sharpe after tax, execution at the CLOSE (automated MOC):")
    print(top_c.drop(columns=["tickers"]).round(3).to_string(index=False))
    print()
    print("TOP by Sharpe after tax, execution at the OPEN (manual):")
    print(top_o.drop(columns=["tickers"]).round(3).to_string(index=False))
    all_ok.to_csv(OUT / "composer_full_ok.csv", index=False)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["eval", "validate", "report", "report_full"])
    ap.add_argument("--min-years", type=float, default=5.0)
    ap.add_argument("--common-start", default="2012-01-03")
    ap.add_argument("--cost", type=float, default=5.0)
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--universe", choices=["core", "all"], default="core")
    ap.add_argument("--max-nodes", type=int, default=2500)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--max-dd", type=float, default=0.5, help="excludes strategies with max DD worse than this")
    ap.add_argument("--detail", type=int, default=5)
    ap.add_argument("--end", default=pd.Timestamp.today().strftime("%Y-%m-%d"))
    ap.add_argument("--score-oos", action="store_true", help="includes the OOS Sharpe in the score (original choice)")
    ap.add_argument("--cached-only", action="store_true", help="validate: only official backtests already in cache")
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    {"eval": cmd_eval, "validate": cmd_validate, "report": cmd_report, "report_full": cmd_report_full}[a.cmd](a)


if __name__ == "__main__":
    main()
