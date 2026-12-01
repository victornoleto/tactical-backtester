"""scripts/signal/m4ux_today.py must reproduce the study's M4UX (scripts/blend4/m4ux.py) day by day."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.signal import m4ux_today as mt


def test_transform_cases():
    W = pd.DataFrame({"QQQ": [0.75, 0.0, 0.25, 0.0], "QLD": [0.25, 0.0, 0.0, 0.0], "SPY": [0.0, 0.0, 0.0, 0.0],
                      "PSQ": [0.0, 0.0, 0.75, 0.5], "SHY": [0.0, 0.5, 0.0, 0.25], "BIL": [0.0, 0.5, 0.0, 0.25]},
                     index=pd.date_range("2024-01-01", periods=4))
    up = pd.Series([True, False, True, True], index=W.index)
    M = mt.m4ux(W, up)
    # B = 2·0.75 + 3·0.25 = 2.25 → TQQQ 0.75; B = 0 → all defense; B = 0.5 − 0.75 < 0 → PSQ 0.25; B = −0.5 → PSQ 0.5
    assert np.allclose(M["TQQQ"], [0.75, 0.0, 0.0, 0.0])
    assert np.allclose(M["PSQ"], [0.0, 0.0, 0.25, 0.5])
    assert np.allclose(M["ZROZ"], [0.25, 0.0, 0.75, 0.5])
    assert np.allclose(M["BIL"], [0.0, 1.0, 0.0, 0.0])
    assert np.allclose(M.sum(axis=1), 1.0)


@pytest.mark.skipif(not Path("data/composer").exists(), reason="needs the study's data cache")
def test_matches_study_m4ux():
    from scripts.blend4 import m4ux
    from scripts.blend4 import optimize_blend4 as m
    from scripts.blend4 import optimize_blend4_long as lg

    ds, _ = lg.prep()  # adds the real ZROZ to the study panel
    ref = m4ux.weights(ds).loc[m.START:]
    W = m.mix(ds).loc[m.START:]
    got = mt.m4ux(W, mt.zroz_up(ds.C["ZROZ"]).reindex(W.index).fillna(False))
    cols = ["TQQQ", "PSQ", "ZROZ", "BIL"]
    diff = (got[cols] - ref.reindex(columns=cols, fill_value=0.0)).abs().max(axis=1)
    assert len(diff) > 3500 and diff.max() < 1e-9


@pytest.mark.skipif(not Path("data/composer").exists(), reason="needs the study's data cache")
def test_decide_end_to_end_on_study_prices():
    """The script's own rules (blend4_today) on the study's closes give the study's M4UX target."""
    from scripts.blend4 import m4ux
    from scripts.blend4 import optimize_blend4_long as lg

    ds, _ = lg.prep()
    C = ds.C[mt.TICKERS].dropna()
    D = mt.decide(C)
    ref = m4ux.weights(ds).reindex(index=D["W"].index, columns=mt.ASSETS, fill_value=0.0)
    diff = (D["W"][mt.ASSETS] - ref).abs().max(axis=1)
    assert len(diff) > 1900 and diff.max() < 1e-9
    assert mt.text(mt.day(D, D["W"].index[-1], share=0.36)).count("SLEEVE OUT OF BAND") == 1


def test_all_defense_day():
    """A day on which no rule holds QQQ/QLD/SPY/PSQ: the target has only defense columns."""
    W = pd.DataFrame({"SHY": [0.5], "BIL": [0.5]}, index=pd.date_range("2024-01-01", periods=1))
    M = mt.m4ux(W, pd.Series([True], index=W.index))
    assert M.loc[:, ["TQQQ", "PSQ", "ZROZ", "BIL"]].iloc[0].tolist() == [0.0, 0.0, 1.0, 0.0]
