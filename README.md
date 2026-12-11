# MCX trend bot

A daily trend-following system for MCX mini commodity futures, built for ₹1.5 lakh of capital with a hard 15% loss limit.

Plan and reasoning: [Automated F&O / commodity trading system: plan](https://claude.ai/artifact/S1vFSqL9HQ7hcHd7pD6DEi)

**Status: phase 1 (backtesting only).** Nothing here places real orders yet.

## How it trades

| Part | Rule |
| --- | --- |
| Markets | Crude oil mini, natural gas mini, gold petal, gold guinea, silver micro, zinc mini, aluminium mini |
| Entry | Close above the 55-day high (long) or below the 55-day low (short), in the direction of the 100-day average. Order at the next day's open. |
| Initial stop | 2 x ATR(20) from the entry price |
| Exit | Trailing stop 3 x ATR from the best price since entry. The stop only tightens. |
| Size | At most 2% of equity (₹3,000) lost at the stop per position, at most 6% across all positions, at most 60% of equity used as margin |
| Kill switch | If equity falls to ₹1,27,500 (15% below ₹1.5 lakh), close everything and stop trading |

Contracts whose one-lot stop is wider than the 2% limit are skipped. With ₹1.5 lakh, that usually means silver micro, zinc mini, aluminium mini and natural gas mini are skipped, leaving crude oil mini and the two small gold contracts.

## Costs modelled

Zerodha MCX non-agri futures charges ([source](https://zerodha.com/charges), Dec 2026): brokerage 0.03% capped at ₹20, CTT 0.01% on sells, MCX transaction 0.0021%, SEBI ₹10 per crore, stamp duty 0.002% on buys, 18% GST. Plus 2 ticks of slippage per fill and one extra round trip each month for the contract roll.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                                   # run the tests
mcxbot sample-data                       # synthetic data, for testing only
mcxbot backtest --out results            # summary + results/trades.csv, equity.csv
```

## Using real data from Zerodha

1. Open a Zerodha account with the commodity (MCX) segment enabled.
2. Create a Kite Connect app at https://developers.kite.trade (₹500 per month, needed for historical data). Set the redirect URL to `http://127.0.0.1`.
3. Put the app's key and secret in your environment (never in this repo):
   ```bash
   export KITE_API_KEY=...
   export KITE_API_SECRET=...
   pip install -e ".[kite]"
   mcxbot kite-login                      # prints a login URL
   mcxbot kite-login --request-token ...  # prints today's access token
   export KITE_ACCESS_TOKEN=...
   mcxbot fetch --years 6                 # writes data/<SYMBOL>.csv
   mcxbot backtest
   ```

## Known limitations

- Kite's continuous daily series is not adjusted at contract rolls, so a roll jump can look like a real price move. Results near roll dates need checking.
- Margins in `instruments.py` are estimates. The live bot will use Kite's margin API.
- Synthetic data results mean nothing about real markets. Only backtests on real Kite data count.

## Roadmap

- [x] Phase 1: cost-aware backtester, strategy, risk manager, Kite data download
- [ ] Phase 1b: run on real data, walk-forward tests, parameter robustness
- [ ] Phase 2: paper broker, daily scheduler on a static-IP VM, Telegram alerts
- [ ] Phase 3: 3 months of paper trading
- [ ] Phase 4: live with 1 lot
