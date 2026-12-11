"""Daily trend-following strategy: Donchian breakout entry, ATR stop and trailing exit.

Decisions are made on the close of day t and executed at the open of day t+1.

  Long entry   close > highest high of the previous `entry_n` days
               and close > SMA(`trend_n`) when the trend filter is on
  Short entry  mirror image, only when `allow_short` is true
  Initial stop entry -/+ `stop_atr` x ATR
  Trailing     long: highest high since entry - `trail_atr` x ATR (never loosens)
               short: lowest low since entry + `trail_atr` x ATR
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import indicators as ind


@dataclass(frozen=True)
class StrategyParams:
    entry_n: int = 55
    trend_n: int = 100
    use_trend_filter: bool = True
    atr_n: int = 20
    stop_atr: float = 2.0
    trail_atr: float = 3.0
    allow_short: bool = True

    @property
    def warmup(self) -> int:
        return max(self.entry_n, self.trend_n if self.use_trend_filter else 0, self.atr_n) + 1


def prepare(df: pd.DataFrame, p: StrategyParams) -> pd.DataFrame:
    """Add indicator and signal columns to an OHLC frame indexed by date."""
    out = df.copy()
    out["atr"] = ind.atr(out, p.atr_n)
    hi = ind.prior_high(out, p.entry_n)
    lo = ind.prior_low(out, p.entry_n)
    long_sig = out["close"] > hi
    short_sig = out["close"] < lo
    if p.use_trend_filter:
        trend = ind.sma(out["close"], p.trend_n)
        long_sig &= out["close"] > trend
        short_sig &= out["close"] < trend
    ready = out["atr"].notna() & hi.notna()
    out["signal"] = 0
    out.loc[ready & long_sig, "signal"] = 1
    if p.allow_short:
        out.loc[ready & short_sig, "signal"] = -1
    return out


def initial_stop(entry_price: float, direction: int, atr: float, p: StrategyParams) -> float:
    return entry_price - direction * p.stop_atr * atr


def trail_stop(current_stop: float, direction: int, extreme: float, atr: float, p: StrategyParams) -> float:
    """Tighten the stop using the best price since entry; never loosen it."""
    candidate = extreme - direction * p.trail_atr * atr
    return max(current_stop, candidate) if direction > 0 else min(current_stop, candidate)
