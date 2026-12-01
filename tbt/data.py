"""Data loading."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRICES = ROOT / "data" / "prices.csv"

# Nominal leverage of each asset (used to measure exposure).
LEVERAGE = {"SPY": 1.0, "QQQ": 1.0, "QLD": 2.0, "TQQQ": 3.0, "CASH": 0.0}


def load_prices(path: str | Path = DEFAULT_PRICES) -> pd.DataFrame:
    """Daily value series (total return) indexed by date."""
    df = pd.read_csv(path, index_col="date", parse_dates=True).sort_index()
    return df.astype(float)


def returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change().fillna(0.0)
