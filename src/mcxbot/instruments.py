"""MCX contract specifications.

`multiplier` is the rupee P&L of one lot for a ₹1 move in the quoted price.
Lot sizes are from MCX contract specs as summarised by AlgoTest (Oct 2026):
https://algotest.in/blog/mcx-lot-size.md  -- MCX revises these, so confirm in Kite
before going live.

`margin_pct` is a rough estimate of initial margin as a share of contract value.
It is only used by the backtester's margin check. The live bot must use the
broker's margin API instead.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Contract:
    symbol: str          # Kite tradingsymbol prefix, e.g. CRUDEOILM
    name: str
    quote_unit: str      # what one price point refers to
    multiplier: float    # ₹ P&L per ₹1 price move, per lot
    tick_size: float     # minimum price step (₹)
    margin_pct: float    # estimated initial margin / contract value


CONTRACTS: dict[str, Contract] = {
    c.symbol: c
    for c in [
        Contract("CRUDEOILM", "Crude oil mini", "₹ per barrel", 10, 1.0, 0.30),
        Contract("NATGASMINI", "Natural gas mini", "₹ per mmBtu", 250, 0.10, 0.30),
        Contract("GOLDPETAL", "Gold petal", "₹ per 1 g", 1, 1.0, 0.10),
        Contract("GOLDGUINEA", "Gold guinea", "₹ per 8 g", 1, 1.0, 0.10),
        Contract("GOLDM", "Gold mini", "₹ per 10 g", 10, 1.0, 0.10),
        Contract("SILVERMIC", "Silver micro", "₹ per kg", 1, 1.0, 0.12),
        Contract("ZINCMINI", "Zinc mini", "₹ per kg", 1000, 0.05, 0.12),
        Contract("ALUMINI", "Aluminium mini", "₹ per kg", 1000, 0.05, 0.12),
        Contract("LEADMINI", "Lead mini", "₹ per kg", 1000, 0.05, 0.12),
    ]
}


def get_contract(symbol: str) -> Contract:
    try:
        return CONTRACTS[symbol.upper()]
    except KeyError as exc:
        known = ", ".join(sorted(CONTRACTS))
        raise KeyError(f"Unknown contract {symbol!r}. Known: {known}") from exc
