"""Load and save daily OHLC data as CSV files, one file per symbol: data/<SYMBOL>.csv."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED = ["open", "high", "low", "close"]


def load_csv(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    if "date" not in df.columns:
        raise ValueError(f"{path}: needs a 'date' column")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    df = df.drop_duplicates("date").set_index("date").sort_index()
    df = df[REQUIRED + [c for c in ("volume",) if c in df.columns]].astype(float)
    bad = (df["high"] < df[["open", "close"]].max(axis=1)) | (df["low"] > df[["open", "close"]].min(axis=1))
    if bad.any():
        raise ValueError(f"{path}: {int(bad.sum())} rows where high/low do not contain open/close")
    return df


def load_dir(directory: str | Path, symbols: list[str]) -> dict[str, pd.DataFrame]:
    directory = Path(directory)
    out = {}
    for sym in symbols:
        f = directory / f"{sym}.csv"
        if not f.exists():
            raise FileNotFoundError(f"No data for {sym}: expected {f}")
        out[sym] = load_csv(f)
    return out


def save_csv(df: pd.DataFrame, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.reset_index().rename(columns={"index": "date"}).to_csv(path, index=False)
