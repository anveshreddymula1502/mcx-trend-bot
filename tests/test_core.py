import numpy as np
import pandas as pd
import pytest

from mcxbot.backtest import run_backtest
from mcxbot.costs import CostModel
from mcxbot.instruments import CONTRACTS
from mcxbot.risk import RiskManager, RiskParams
from mcxbot.sample_data import synthetic_ohlc
from mcxbot.strategy import StrategyParams

CRUDE = {"CRUDEOILM": CONTRACTS["CRUDEOILM"]}
FAST = StrategyParams(entry_n=10, trend_n=20, atr_n=5, stop_atr=2.0, trail_atr=3.0)


def frame(closes, spread=5.0, open_gap=None):
    closes = np.asarray(closes, dtype=float)
    opens = np.r_[closes[0], closes[:-1]] if open_gap is None else open_gap
    df = pd.DataFrame(
        {
            "open": opens,
            "high": np.maximum(opens, closes) + spread,
            "low": np.minimum(opens, closes) - spread,
            "close": closes,
        },
        index=pd.bdate_range("2024-01-01", periods=len(closes)),
    )
    return df


# --- costs -----------------------------------------------------------------

def test_crude_mini_order_costs():
    cm = CostModel()
    # ₹5,500 x 10 bbl = ₹55,000 turnover: brokerage 0.03% = ₹16.50 (< ₹20 cap)
    assert cm.order_cost(5500, 10, 1, "BUY") == pytest.approx(22.00, abs=0.01)
    assert cm.order_cost(5500, 10, 1, "SELL") == pytest.approx(26.40, abs=0.01)


def test_brokerage_is_capped_at_20():
    cm = CostModel()
    big = cm.order_cost(170000, 1, 1, "BUY")  # 0.03% of ₹1.7 lakh = ₹51 -> capped
    assert big == pytest.approx(20 + 3.57 + 0.17 + 3.4 + 0.18 * (20 + 3.57 + 0.17), abs=0.05)


# --- risk ------------------------------------------------------------------

def size(rm, **kw):
    base = dict(equity=150_000, price=5500, stop_distance=100, multiplier=10, margin_pct=0.3,
                round_trip_cost_per_lot=50, open_risk=0, margin_used=0)
    base.update(kw)
    return rm.size_entry(**base)


def test_sizing_respects_per_trade_risk():
    d = size(RiskManager(RiskParams()))
    assert d.lots == 2 and d.reason == "ok"  # ₹3,000 budget / ₹1,050 per lot


def test_sizing_skips_when_one_lot_is_too_risky():
    d = size(RiskManager(RiskParams()), stop_distance=400)
    assert d.lots == 0 and "per-trade" in d.reason


def test_sizing_respects_open_risk_cap():
    d = size(RiskManager(RiskParams()), open_risk=8_500)
    assert d.lots == 0 and "open-risk" in d.reason


def test_kill_switch_latches():
    rm = RiskManager(RiskParams())
    assert not rm.check_kill_switch(130_000)
    assert rm.check_kill_switch(127_500)
    assert rm.check_kill_switch(200_000)  # stays halted
    assert size(rm).lots == 0


# --- backtest ----------------------------------------------------------------

def test_uptrend_then_drop_gives_profitable_long():
    closes = [5000] * 30 + list(np.linspace(5000, 6500, 60)) + list(np.linspace(6500, 5800, 20))
    res = run_backtest({"CRUDEOILM": frame(closes)}, CRUDE, FAST, RiskParams())
    longs = [t for t in res.trades if t.direction == 1]
    assert longs, "expected a long breakout trade"
    assert longs[0].net_pnl > 0
    assert longs[0].exit_reason.startswith("stop")


def test_entry_is_next_day_open_not_signal_close():
    closes = [5000] * 30 + list(np.linspace(5000, 6000, 40))
    df = frame(closes)
    res = run_backtest({"CRUDEOILM": df}, CRUDE, FAST, RiskParams(), slippage_ticks=0)
    t = res.trades[0]
    assert t.entry_price == pytest.approx(df.loc[t.entry_date, "open"])


def test_gap_through_stop_fills_at_open():
    closes = [5000] * 30 + list(np.linspace(5000, 6000, 40)) + [6000, 5000]
    opens = np.r_[closes[0], closes[:-1]].astype(float)
    opens[-1] = 5000  # gap far below any stop
    res = run_backtest({"CRUDEOILM": frame(closes, open_gap=opens)}, CRUDE, FAST, RiskParams(), slippage_ticks=0)
    gap = [t for t in res.trades if t.exit_reason == "stop (gap)"]
    assert gap and gap[0].exit_price == pytest.approx(5000)


def test_kill_switch_flattens_and_stops_trading():
    closes = [5000] * 30 + list(np.linspace(5000, 6000, 40)) + [6000, 3000] + list(np.linspace(3000, 4500, 60))
    opens = np.r_[closes[0], closes[:-1]].astype(float)
    opens[71] = 3000
    loose = RiskParams(risk_per_trade_pct=0.5, max_open_risk_pct=1.0, max_margin_pct=5.0, max_lots=50)
    res = run_backtest({"CRUDEOILM": frame(closes, open_gap=opens)}, CRUDE, FAST, loose)
    assert res.halted_on is not None
    assert all(t.entry_date <= res.halted_on for t in res.trades)


def test_synthetic_portfolio_runs_end_to_end():
    syms = ["CRUDEOILM", "GOLDPETAL", "NATGASMINI"]
    data = {s: synthetic_ohlc(s, days=800, seed=i) for i, s in enumerate(syms)}
    res = run_backtest(data, {s: CONTRACTS[s] for s in syms}, StrategyParams(), RiskParams())
    assert len(res.equity) > 700
    assert res.equity.iloc[-1] > 0
    for t in res.trades:
        assert t.exit_date >= t.entry_date
