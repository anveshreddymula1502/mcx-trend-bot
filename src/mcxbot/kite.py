"""Zerodha Kite Connect helpers: daily login and continuous daily history for MCX futures.

Needs the `kiteconnect` package and a Kite Connect app (₹500/month for data).
Credentials come from environment variables, never from files in the repo:
  KITE_API_KEY, KITE_API_SECRET  -- from https://developers.kite.trade
  KITE_ACCESS_TOKEN              -- produced each trading day by `mcxbot kite-login`

Kite returns continuous daily candles for futures when `continuous=True`, using
the current contract's instrument token. Continuous data is daily-only and is
not back-adjusted for rolls.
"""
from __future__ import annotations

import datetime as dt
import os

import pandas as pd

MAX_DAYS_PER_CALL = 1900  # Kite allows up to 2000 days of daily candles per request


def _client(with_token: bool = True):
    try:
        from kiteconnect import KiteConnect
    except ImportError as exc:  # pragma: no cover - depends on optional package
        raise SystemExit("Install the Kite client first: pip install kiteconnect") from exc
    api_key = os.environ.get("KITE_API_KEY")
    if not api_key:
        raise SystemExit("Set KITE_API_KEY in your environment.")
    kite = KiteConnect(api_key=api_key)
    if with_token:
        token = os.environ.get("KITE_ACCESS_TOKEN")
        if not token:
            raise SystemExit("Set KITE_ACCESS_TOKEN (run `mcxbot kite-login` first).")
        kite.set_access_token(token)
    return kite


def login_url() -> str:
    return _client(with_token=False).login_url()


def exchange_request_token(request_token: str) -> str:
    secret = os.environ.get("KITE_API_SECRET")
    if not secret:
        raise SystemExit("Set KITE_API_SECRET in your environment.")
    session = _client(with_token=False).generate_session(request_token, api_secret=secret)
    return session["access_token"]


def nearest_future_token(instruments: list[dict], symbol: str, today: dt.date) -> int:
    futs = [
        i for i in instruments
        if i.get("name") == symbol and i.get("instrument_type") == "FUT" and i["expiry"] >= today
    ]
    if not futs:
        raise ValueError(f"No live MCX future found for {symbol}")
    return min(futs, key=lambda i: i["expiry"])["instrument_token"]


def fetch_continuous_daily(symbol: str, start: dt.date, end: dt.date, kite=None) -> pd.DataFrame:
    kite = kite or _client()
    token = nearest_future_token(kite.instruments("MCX"), symbol, dt.date.today())
    chunks = []
    cursor = start
    while cursor <= end:
        stop = min(end, cursor + dt.timedelta(days=MAX_DAYS_PER_CALL))
        rows = kite.historical_data(token, cursor, stop, "day", continuous=True)
        if rows:
            chunks.append(pd.DataFrame(rows))
        cursor = stop + dt.timedelta(days=1)
    if not chunks:
        raise ValueError(f"Kite returned no history for {symbol}")
    df = pd.concat(chunks, ignore_index=True)
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    return df.drop_duplicates("date").set_index("date").sort_index()[["open", "high", "low", "close", "volume"]]
