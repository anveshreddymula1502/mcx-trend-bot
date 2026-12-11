"""Performance summary for a backtest."""
from __future__ import annotations

import math

import pandas as pd

from .backtest import BacktestResult


def summarize(result: BacktestResult, starting_capital: float) -> dict:
    eq = result.equity
    trades = result.trades_frame()
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9) if len(eq) > 1 else 0
    final = float(eq.iloc[-1]) if len(eq) else starting_capital
    rets = eq.pct_change().dropna()
    drawdown = eq / eq.cummax() - 1 if len(eq) else pd.Series(dtype=float)

    wins = trades[trades["net_pnl"] > 0] if len(trades) else trades
    losses = trades[trades["net_pnl"] <= 0] if len(trades) else trades
    gross_win = wins["net_pnl"].sum() if len(trades) else 0.0
    gross_loss = -losses["net_pnl"].sum() if len(trades) else 0.0

    skipped = pd.DataFrame(result.skipped)
    return {
        "period": f"{eq.index[0].date()} to {eq.index[-1].date()}" if len(eq) else "n/a",
        "final_equity": round(final, 0),
        "total_return_pct": round((final / starting_capital - 1) * 100, 2),
        "cagr_pct": round(((final / starting_capital) ** (1 / years) - 1) * 100, 2) if years and final > 0 else None,
        "max_drawdown_pct": round(float(drawdown.min()) * 100, 2) if len(drawdown) else 0.0,
        "sharpe": round(float(rets.mean() / rets.std() * math.sqrt(252)), 2) if len(rets) > 1 and rets.std() > 0 else None,
        "trades": int(len(trades)),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if len(trades) else None,
        "avg_win": round(float(wins["net_pnl"].mean()), 0) if len(wins) else None,
        "avg_loss": round(float(losses["net_pnl"].mean()), 0) if len(losses) else None,
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "total_costs": round(float(trades["costs"].sum()), 0) if len(trades) else 0.0,
        "kill_switch_hit": str(result.halted_on.date()) if result.halted_on is not None else "no",
        "skipped_signals": skipped["reason"].value_counts().to_dict() if len(skipped) else {},
        "skipped_by_symbol": skipped["symbol"].value_counts().to_dict() if len(skipped) else {},
        "trades_by_symbol": trades["symbol"].value_counts().to_dict() if len(trades) else {},
    }


def format_summary(s: dict) -> str:
    width = max(len(k) for k in s)
    return "\n".join(f"{k.ljust(width)}  {v}" for k, v in s.items())
