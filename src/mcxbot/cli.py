"""Command line entry point: `mcxbot <command>`."""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from .backtest import run_backtest
from .config import load_settings
from .data import load_dir, save_csv
from .report import format_summary, summarize

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config" / "config.toml"


def cmd_backtest(args) -> None:
    s = load_settings(args.config)
    data = load_dir(args.data or s.data_dir, s.symbols)
    result = run_backtest(data, s.contracts, s.strategy, s.risk, slippage_ticks=s.slippage_ticks)
    summary = summarize(result, s.risk.starting_capital)
    print(format_summary(summary))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    result.trades_frame().to_csv(out / "trades.csv", index=False)
    result.equity.to_csv(out / "equity.csv")
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    print(f"\nTrades, equity curve and summary written to {out}/")


def cmd_sample_data(args) -> None:
    from .sample_data import synthetic_ohlc

    s = load_settings(args.config)
    target = Path(args.data or s.data_dir)
    for i, sym in enumerate(s.symbols):
        save_csv(synthetic_ohlc(sym, days=args.days, seed=args.seed + i), target / f"{sym}.csv")
    print(f"Wrote SYNTHETIC data for {len(s.symbols)} symbols to {target}/ (for testing only)")


def cmd_kite_login(args) -> None:
    from . import kite

    if not args.request_token:
        print("1. Open this URL, log in to Zerodha, and copy request_token from the redirect URL:")
        print("  ", kite.login_url())
        print("2. Run: mcxbot kite-login --request-token <token>")
        return
    token = kite.exchange_request_token(args.request_token)
    print("Access token for today (export it as KITE_ACCESS_TOKEN):")
    print(token)


def cmd_fetch(args) -> None:
    from . import kite

    s = load_settings(args.config)
    target = Path(args.data or s.data_dir)
    end = dt.date.today()
    start = end - dt.timedelta(days=int(args.years * 365))
    for sym in s.symbols:
        df = kite.fetch_continuous_daily(sym, start, end)
        save_csv(df, target / f"{sym}.csv")
        print(f"{sym}: {len(df)} days, {df.index[0].date()} to {df.index[-1].date()}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="mcxbot", description="MCX daily trend-following bot")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("backtest", help="run a backtest on CSV data")
    b.add_argument("--data", help="folder with <SYMBOL>.csv files")
    b.add_argument("--out", default="results")
    b.set_defaults(func=cmd_backtest)

    sd = sub.add_parser("sample-data", help="write synthetic data for testing")
    sd.add_argument("--data")
    sd.add_argument("--days", type=int, default=1500)
    sd.add_argument("--seed", type=int, default=7)
    sd.set_defaults(func=cmd_sample_data)

    kl = sub.add_parser("kite-login", help="daily Zerodha login")
    kl.add_argument("--request-token")
    kl.set_defaults(func=cmd_kite_login)

    f = sub.add_parser("fetch", help="download continuous daily history from Kite")
    f.add_argument("--data")
    f.add_argument("--years", type=float, default=6)
    f.set_defaults(func=cmd_fetch)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
