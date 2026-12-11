"""Transaction costs for MCX non-agri commodity futures at Zerodha.

Rates from https://zerodha.com/charges (checked 11 Dec 2026):
  brokerage   0.03% or ₹20 per executed order, whichever is lower
  CTT         0.01% on the sell side (non-agri)
  MCX txn     0.0021%
  SEBI        ₹10 per crore
  stamp duty  0.002% on the buy side
  GST         18% on (brokerage + SEBI + transaction charges)
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CostModel:
    brokerage_pct: float = 0.0003
    brokerage_cap: float = 20.0
    ctt_sell_pct: float = 0.0001
    exchange_txn_pct: float = 0.000021
    sebi_per_crore: float = 10.0
    stamp_buy_pct: float = 0.00002
    gst_pct: float = 0.18

    def order_cost(self, price: float, multiplier: float, lots: int, side: str) -> float:
        """All statutory and broker charges for one executed order, in ₹."""
        if lots <= 0:
            return 0.0
        side = side.upper()
        if side not in ("BUY", "SELL"):
            raise ValueError(f"side must be BUY or SELL, got {side!r}")
        turnover = abs(price) * multiplier * lots
        brokerage = min(self.brokerage_cap, self.brokerage_pct * turnover)
        txn = self.exchange_txn_pct * turnover
        sebi = self.sebi_per_crore * turnover / 1e7
        ctt = self.ctt_sell_pct * turnover if side == "SELL" else 0.0
        stamp = self.stamp_buy_pct * turnover if side == "BUY" else 0.0
        gst = self.gst_pct * (brokerage + txn + sebi)
        return brokerage + txn + sebi + ctt + stamp + gst

    def round_trip(self, price: float, multiplier: float, lots: int) -> float:
        return self.order_cost(price, multiplier, lots, "BUY") + self.order_cost(
            price, multiplier, lots, "SELL"
        )
