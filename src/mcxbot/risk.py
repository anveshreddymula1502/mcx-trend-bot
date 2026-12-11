"""Risk manager: position sizing, portfolio limits and the 15% kill switch.

Every order the bot places, in backtest, paper or live mode, must pass through
`RiskManager.size_entry`. Nothing else in the code decides position size.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RiskParams:
    starting_capital: float = 150_000
    max_loss_pct: float = 0.15          # kill switch: stop at 15% below starting capital
    risk_per_trade_pct: float = 0.02    # loss at the stop, per position
    max_open_risk_pct: float = 0.06     # sum of all positions' loss-at-stop
    max_margin_pct: float = 0.60        # share of equity that may be blocked as margin
    max_lots: int = 5

    @property
    def kill_level(self) -> float:
        return self.starting_capital * (1 - self.max_loss_pct)


@dataclass(frozen=True)
class SizingDecision:
    lots: int
    reason: str  # "ok" or why the trade was skipped


class RiskManager:
    def __init__(self, params: RiskParams):
        self.p = params
        self.halted = False

    def check_kill_switch(self, equity: float) -> bool:
        """Return True (and latch) once equity falls to or below the kill level."""
        if equity <= self.p.kill_level:
            self.halted = True
        return self.halted

    def size_entry(
        self,
        *,
        equity: float,
        price: float,
        stop_distance: float,
        multiplier: float,
        margin_pct: float,
        round_trip_cost_per_lot: float,
        open_risk: float,
        margin_used: float,
    ) -> SizingDecision:
        if self.halted:
            return SizingDecision(0, "kill switch active")
        if stop_distance <= 0 or price <= 0:
            return SizingDecision(0, "invalid stop or price")

        risk_per_lot = stop_distance * multiplier + round_trip_cost_per_lot
        trade_budget = self.p.risk_per_trade_pct * equity
        lots = math.floor(trade_budget / risk_per_lot)
        if lots < 1:
            return SizingDecision(0, "one lot risks more than the per-trade limit")

        room = self.p.max_open_risk_pct * equity - open_risk
        lots = min(lots, math.floor(room / risk_per_lot)) if room > 0 else 0
        if lots < 1:
            return SizingDecision(0, "portfolio open-risk limit reached")

        margin_per_lot = price * multiplier * margin_pct
        margin_room = self.p.max_margin_pct * equity - margin_used
        lots = min(lots, math.floor(margin_room / margin_per_lot)) if margin_room > 0 else 0
        if lots < 1:
            return SizingDecision(0, "not enough free margin")

        # Never let one trade breach the kill level on its own.
        if equity - lots * risk_per_lot < self.p.kill_level:
            lots = math.floor((equity - self.p.kill_level) / risk_per_lot)
            if lots < 1:
                return SizingDecision(0, "trade could breach the 15% loss limit")

        return SizingDecision(min(lots, self.p.max_lots), "ok")
