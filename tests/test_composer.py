from pathlib import Path

import pandas as pd
import pytest

from tbt.composer import Symphony, composer_backtest_frames

D = Path(__file__).resolve().parent.parent / "data" / "composer"
SYM, BT, PX = D / "baeJiuASyGwMZGYRfQmn_symphony.json", D / "baeJiuASyGwMZGYRfQmn_backtest.json", D / "etf_prices.csv"


@pytest.mark.skipif(not (SYM.exists() and BT.exists() and PX.exists()), reason="Composer data missing")
def test_symphony_matches_composer_allocations():
    px = pd.read_csv(PX, index_col="date", parse_dates=True)
    W = Symphony.load(SYM).weights(px)
    _, cw = composer_backtest_frames(BT)
    cw = cw.drop(columns=[c for c in cw if c.startswith("$")])
    common = cw.index.intersection(W.index)
    l1 = (W.reindex(columns=cw.columns, fill_value=0).loc[common] - cw.loc[common]).abs().sum(axis=1)
    assert (l1 < 0.05).mean() > 0.999


@pytest.mark.parametrize("sid,min_match", [("NZjSgvdVcmFovL6trO0k", 0.99),   # filter over groups
                                           ("vXevt0nU2pJ694NU7PyD", 0.99),   # inverse-vol over groups
                                           ("Jz4pndF9A7Ytw28L6N5M", 0.99)])  # Beat The Market V2
def test_more_symphonies_match_composer(sid, min_match):
    from tbt.ohlc import CACHE, panel

    sym_p, bt_p = D / f"{sid}_symphony.json", D / f"{sid}_backtest.json"
    if not (sym_p.exists() and bt_p.exists()):
        pytest.skip("data missing")
    sym = Symphony.load(sym_p)
    if not all((CACHE / f"{t}.csv").exists() for t in sym.tickers()):
        pytest.skip("OHLC missing")
    data = {t: pd.read_csv(CACHE / f"{t}.csv", index_col="date", parse_dates=True) for t in sym.tickers()}
    C = panel(data, "close")
    C = C.loc[C.notna().all(axis=1).idxmax():]
    W = sym.weights(C)
    _, cw = composer_backtest_frames(bt_p)
    cw = cw.drop(columns=[c for c in cw if c.startswith("$")])
    common = cw.index.intersection(W.index)
    l1 = (W.reindex(columns=cw.columns, fill_value=0).loc[common] - cw.loc[common]).abs().sum(axis=1)
    assert (l1 < 0.05).mean() >= min_match
