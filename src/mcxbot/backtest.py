"""Event-driven daily backtester for a basket of MCX futures with shared capital.

Timing on each day d:
  1. Flatten everything at the open if the kill switch fired on the previous close.
  2. Fill entry orders (signalled on the previous close) at the open, plus slippage.
  3. Check stops against the day's range. A gap through a stop fills at the open.
  4. Charge a roll (one extra round trip) for positions held into a new month.
  5. Tighten trailing stops, mark equity to the close, check the kill switch.
  6. Read signals on the close and size orders for the next open.

Known limitation: Kite's continuous daily series is not back-adjusted, so price
jumps at contract rolls appear as real moves. The roll cost is charged, but
the jump itself can create false P&L. See README.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .costs import CostModel
from .instruments import Contract
from .risk import RiskManager, RiskParams
from .strategy import StrategyParams, initial_stop, prepare, trail_stop


@dataclass
class Position:
    symbol: str
    direction: int
    lots: int
    entry_date: pd.Timestamp
    entry_price: float
    stop: float
    extreme: float
    costs: float = 0.0
    last_close: float = 0.0


@dataclass
class Trade:
    symbol: str
    direction: int
    lots: int
    entry_date: pd.Timestamp
    entry_price: float
    exit_date: pd.Timestamp
    exit_price: float
    gross_pnl: float
    costs: float
    exit_reason: str

    @property
    def net_pnl(self) -> float:
        return self.gross_pnl - self.costs


@dataclass
class BacktestResult:
    equity: pd.Series
    trades: list[Trade]
    skipped: list[dict]
    halted_on: pd.Timestamp | None
    params: dict = field(default_factory=dict)

    def trades_frame(self) -> pd.DataFrame:
        rows = [{**t.__dict__, "net_pnl": t.net_pnl} for t in self.trades]
        return pd.DataFrame(rows)


def run_backtest(
    data: dict[str, pd.DataFrame],
    contracts: dict[str, Contract],
    strategy: StrategyParams,
    risk: RiskParams,
    costs: CostModel | None = None,
    slippage_ticks: float = 2.0,
) -> BacktestResult:
    costs = costs or CostModel()
    rm = RiskManager(risk)
    frames = {s: prepare(df, strategy) for s, df in data.items()}
    dates = sorted(set().union(*(f.index for f in frames.values())))

    cash = risk.starting_capital
    positions: dict[str, Position] = {}
    pending: dict[str, tuple[int, int, float]] = {}  # symbol -> (direction, lots, atr)
    trades: list[Trade] = []
    skipped: list[dict] = []
    equity_curve: dict[pd.Timestamp, float] = {}
    flatten_pending = False
    halted_on = None
    last_month: dict[str, int] = {}

    def slip(sym: str) -> float:
        return slippage_ticks * contracts[sym].tick_size

    def close_position(pos: Position, date, price: float, reason: str) -> None:
        nonlocal cash
        c = contracts[pos.symbol]
        side = "SELL" if pos.direction > 0 else "BUY"
        exit_cost = costs.order_cost(price, c.multiplier, pos.lots, side)
        gross = pos.direction * (price - pos.entry_price) * c.multiplier * pos.lots
        cash += gross - exit_cost
        trades.append(
            Trade(pos.symbol, pos.direction, pos.lots, pos.entry_date, pos.entry_price,
                  date, price, gross, pos.costs + exit_cost, reason)
        )
        del positions[pos.symbol]

    for d in dates:
        bars = {s: f.loc[d] for s, f in frames.items() if d in f.index}

        # 1. Kill-switch flatten at the open.
        if flatten_pending:
            for sym in list(positions):
                if sym in bars:
                    pos = positions[sym]
                    px = bars[sym]["open"] - pos.direction * slip(sym)
                    close_position(pos, d, px, "kill switch")
            flatten_pending = bool(positions)

        # 2. Entries at the open.
        for sym, (direction, lots, atr_sig) in pending.items():
            if sym not in bars or rm.halted:
                continue
            c = contracts[sym]
            fill = bars[sym]["open"] + direction * slip(sym)
            entry_cost = costs.order_cost(fill, c.multiplier, lots, "BUY" if direction > 0 else "SELL")
            cash -= entry_cost
            positions[sym] = Position(
                sym, direction, lots, d, fill,
                initial_stop(fill, direction, atr_sig, strategy), fill, entry_cost, fill,
            )
            last_month[sym] = d.month
        pending.clear()

        # 3. Stops.
        for sym in list(positions):
            if sym not in bars:
                continue
            pos, bar = positions[sym], bars[sym]
            if pos.direction > 0:
                if bar["open"] <= pos.stop:
                    close_position(pos, d, bar["open"] - slip(sym), "stop (gap)")
                elif bar["low"] <= pos.stop:
                    close_position(pos, d, pos.stop - slip(sym), "stop")
            else:
                if bar["open"] >= pos.stop:
                    close_position(pos, d, bar["open"] + slip(sym), "stop (gap)")
                elif bar["high"] >= pos.stop:
                    close_position(pos, d, pos.stop + slip(sym), "stop")

        # 4-5. Rolls, trailing stops, mark to market.
        for sym, pos in positions.items():
            if sym not in bars:
                continue
            bar, c = bars[sym], contracts[sym]
            if last_month.get(sym) != d.month:
                roll = costs.round_trip(bar["close"], c.multiplier, pos.lots)
                cash -= roll
                pos.costs += roll
                last_month[sym] = d.month
            pos.extreme = max(pos.extreme, bar["high"]) if pos.direction > 0 else min(pos.extreme, bar["low"])
            if pd.notna(bar["atr"]):
                pos.stop = trail_stop(pos.stop, pos.direction, pos.extreme, bar["atr"], strategy)
            pos.last_close = bar["close"]

        unrealized = sum(
            p.direction * (p.last_close - p.entry_price) * contracts[s].multiplier * p.lots
            for s, p in positions.items()
        )
        equity = cash + unrealized
        equity_curve[d] = equity

        if not rm.halted and rm.check_kill_switch(equity):
            halted_on = d
        if rm.halted:
            flatten_pending = bool(positions)
            continue

        # 6. Signals on the close -> orders for the next open.
        open_risk = sum(
            max(0.0, p.direction * (p.last_close - p.stop)) * contracts[s].multiplier * p.lots
            for s, p in positions.items()
        )
        margin_used = sum(
            p.last_close * contracts[s].multiplier * contracts[s].margin_pct * p.lots
            for s, p in positions.items()
        )
        for sym, bar in bars.items():
            sig = int(bar["signal"])
            if sig == 0 or sym in positions:
                continue
            c = contracts[sym]
            stop_dist = strategy.stop_atr * bar["atr"]
            decision = rm.size_entry(
                equity=equity, price=bar["close"], stop_distance=stop_dist,
                multiplier=c.multiplier, margin_pct=c.margin_pct,
                round_trip_cost_per_lot=costs.round_trip(bar["close"], c.multiplier, 1),
                open_risk=open_risk, margin_used=margin_used,
            )
            if decision.lots == 0:
                skipped.append({"date": d, "symbol": sym, "direction": sig, "reason": decision.reason})
                continue
            pending[sym] = (sig, decision.lots, bar["atr"])
            open_risk += decision.lots * stop_dist * c.multiplier
            margin_used += decision.lots * bar["close"] * c.multiplier * c.margin_pct

    # Close anything still open at the last available close.
    for sym in list(positions):
        pos = positions[sym]
        close_position(pos, dates[-1], pos.last_close, "end of data")
    if dates:
        equity_curve[dates[-1]] = cash

    return BacktestResult(
        equity=pd.Series(equity_curve, name="equity").sort_index(),
        trades=trades,
        skipped=skipped,
        halted_on=halted_on,
        params={"strategy": strategy.__dict__, "risk": risk.__dict__, "slippage_ticks": slippage_ticks},
    )
