"""Indicators. Every value on row t uses only data up to and including day t."""
from __future__ import annotations

import pandas as pd


def true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift(1)
    ranges = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
        axis=1,
    )
    return ranges.max(axis=1)


def atr(df: pd.DataFrame, n: int = 20) -> pd.Series:
    """Wilder's average true range."""
    return true_range(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def prior_high(df: pd.DataFrame, n: int) -> pd.Series:
    """Highest high of the n days before today (today excluded)."""
    return df["high"].rolling(n, min_periods=n).max().shift(1)


def prior_low(df: pd.DataFrame, n: int) -> pd.Series:
    return df["low"].rolling(n, min_periods=n).min().shift(1)


def sma(series: pd.Series, n: int) -> pd.Series:
    return series.rolling(n, min_periods=n).mean()
