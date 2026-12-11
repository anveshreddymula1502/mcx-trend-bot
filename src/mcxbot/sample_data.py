"""Synthetic OHLC data for testing the pipeline before real data is available.

The series switch randomly between up-trend, down-trend and sideways regimes.
Backtest results on this data say nothing about real markets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Rough starting price and daily volatility per contract, for realistic scale only.
PROFILES = {
    "CRUDEOILM": (5500.0, 0.022),
    "NATGASMINI": (300.0, 0.035),
    "GOLDPETAL": (13000.0, 0.010),
    "GOLDGUINEA": (104000.0, 0.010),
    "GOLDM": (130000.0, 0.010),
    "SILVERMIC": (170000.0, 0.018),
    "ZINCMINI": (280.0, 0.014),
    "ALUMINI": (250.0, 0.012),
    "LEADMINI": (180.0, 0.011),
}


def synthetic_ohlc(symbol: str, days: int = 1500, seed: int = 0, start: str = "2020-01-01") -> pd.DataFrame:
    price0, vol = PROFILES.get(symbol, (1000.0, 0.015))
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, periods=days)
    drifts = np.array([0.0015, -0.0015, 0.0])
    regime = rng.integers(0, 3)
    closes, opens, highs, lows = [], [], [], []
    prev = price0
    for _ in range(days):
        if rng.random() < 1 / 80:
            regime = rng.integers(0, 3)
        gap = rng.normal(0, vol * 0.3)
        o = prev * np.exp(gap)
        c = o * np.exp(drifts[regime] + rng.normal(0, vol * 0.9))
        span = abs(rng.normal(0, vol * 0.6))
        h = max(o, c) * np.exp(span * rng.random())
        low = min(o, c) * np.exp(-span * rng.random())
        opens.append(o), closes.append(c), highs.append(h), lows.append(low)
        prev = c
    df = pd.DataFrame({"open": opens, "high": highs, "low": lows, "close": closes}, index=dates)
    df.index.name = "date"
    return df.round(2)
