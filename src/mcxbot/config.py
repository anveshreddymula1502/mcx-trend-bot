"""Read config/config.toml into typed parameter objects."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .instruments import Contract, get_contract
from .risk import RiskParams
from .strategy import StrategyParams


@dataclass(frozen=True)
class Settings:
    symbols: list[str]
    contracts: dict[str, Contract]
    strategy: StrategyParams
    risk: RiskParams
    slippage_ticks: float
    data_dir: Path


def load_settings(path: str | Path) -> Settings:
    path = Path(path)
    raw = tomllib.loads(path.read_text())
    symbols = [s.upper() for s in raw["universe"]["symbols"]]
    contracts = {s: get_contract(s) for s in symbols}
    data_dir = Path(raw.get("data", {}).get("dir", "data"))
    if not data_dir.is_absolute():
        data_dir = (path.parent.parent / data_dir).resolve()
    return Settings(
        symbols=symbols,
        contracts=contracts,
        strategy=StrategyParams(**raw.get("strategy", {})),
        risk=RiskParams(**raw.get("risk", {})),
        slippage_ticks=float(raw.get("execution", {}).get("slippage_ticks", 2.0)),
        data_dir=data_dir,
    )
