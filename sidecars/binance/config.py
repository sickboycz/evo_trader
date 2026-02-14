from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from engine_py.policy.symbols import (
    CURATED_POLICY_STRICT,
    DEFAULT_CURATED_BASE_ALLOWLIST,
    parse_stable_quotes,
    parse_allowlist,
    parse_symbol_list,
    validate_btc_stable_symbol,
    validate_symbol_for_curated_policy,
    validate_stable_symbol_with_allowlist,
)


def _parse_bool(raw: str, default: bool) -> bool:
    value = (raw or "").strip().lower()
    if value == "":
        return default
    return value in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class BinanceConfig:
    venue_mode: str
    execution_mode: str
    live_trading_enabled: bool
    binance_marketdata_only: bool
    api_base_url: str
    ws_base_url: str
    timeout_sec: float
    max_retries: int
    backoff_base_sec: float
    ws_stale_s: float
    ws_gap_tolerance_s: float
    trading_symbol: str
    stable_quotes: tuple[str, ...]
    universe_mode: str
    curated_symbols: tuple[str, ...]
    max_symbols: int
    base_allowlist: tuple[str, ...]
    quote_allowlist: tuple[str, ...]
    curated_policy: str

    def validate_policy(self) -> None:
        if self.venue_mode not in {"market_data_only", "broker_trade"}:
            raise ValueError(f"invalid VENUE_MODE={self.venue_mode}")
        if self.execution_mode not in {"local_paper", "broker_paper", "broker_live"}:
            raise ValueError(f"invalid EXECUTION_MODE={self.execution_mode}")

        if self.venue_mode == "market_data_only":
            if not self.binance_marketdata_only:
                raise ValueError("BINANCE_MARKETDATA_ONLY must be enabled when VENUE_MODE=market_data_only")
            if self.execution_mode != "local_paper":
                raise ValueError("EXECUTION_MODE must be local_paper when VENUE_MODE=market_data_only")
            if self.universe_mode == "btc_only":
                validate_btc_stable_symbol(self.trading_symbol, self.quote_allowlist)
            elif self.universe_mode in {"btc_eth", "curated_list"}:
                validate_symbol_for_curated_policy(
                    self.trading_symbol,
                    stable_quotes=self.quote_allowlist,
                    base_allowlist=self.base_allowlist,
                    curated_policy=self.curated_policy,
                )
                if self.universe_mode == "btc_eth":
                    validate_stable_symbol_with_allowlist(
                        self.trading_symbol,
                        stable_quotes=self.quote_allowlist,
                        base_allowlist=("BTC", "ETH"),
                    )
            else:
                raise ValueError("UNIVERSE_MODE must be btc_only|btc_eth|curated_list")

            if self.universe_mode == "curated_list" and not self.curated_symbols:
                raise ValueError("CURATED_SYMBOLS required when UNIVERSE_MODE=curated_list")
            if self.max_symbols <= 0:
                raise ValueError("MAX_SYMBOLS must be >= 1")

        if self.live_trading_enabled:
            raise ValueError("LIVE_TRADING_ENABLED must remain disabled in this patch")

    @property
    def policy(self) -> str:
        return "market_data_only" if self.venue_mode == "market_data_only" else "broker_trade"


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key and key not in os.environ:
            os.environ[key] = value


def from_env(env_file: str = "config/runtime.env") -> BinanceConfig:
    load_env_file(Path(env_file))
    stable_quotes = parse_stable_quotes(os.environ.get("STABLECOIN_QUOTES", ""))
    quote_allowlist = parse_stable_quotes(os.environ.get("QUOTE_ALLOWLIST", ",".join(stable_quotes)))
    base_allowlist = parse_allowlist(
        os.environ.get("BASE_ALLOWLIST", ""),
        fallback=DEFAULT_CURATED_BASE_ALLOWLIST,
    )
    curated_policy = os.environ.get("CURATED_POLICY", CURATED_POLICY_STRICT).strip().lower()
    universe_mode = os.environ.get("UNIVERSE_MODE", "btc_only").strip().lower()
    curated_symbols: tuple[str, ...] = ()
    if universe_mode == "curated_list":
        curated_symbols = parse_symbol_list(
            os.environ.get("CURATED_SYMBOLS", ""),
            stable_quotes=quote_allowlist,
            base_allowlist=base_allowlist,
            curated_policy=curated_policy,
        )
    config = BinanceConfig(
        venue_mode=os.environ.get("VENUE_MODE", "market_data_only").strip(),
        execution_mode=os.environ.get("EXECUTION_MODE", "local_paper").strip(),
        live_trading_enabled=_parse_bool(os.environ.get("LIVE_TRADING_ENABLED", "0"), default=False),
        binance_marketdata_only=_parse_bool(os.environ.get("BINANCE_MARKETDATA_ONLY", "1"), default=True),
        api_base_url=os.environ.get("BINANCE_API_BASE_URL", "https://api.binance.com").strip().rstrip("/"),
        ws_base_url=os.environ.get("BINANCE_WS_BASE_URL", "wss://stream.binance.com:9443/ws").strip(),
        timeout_sec=float(os.environ.get("BINANCE_HTTP_TIMEOUT_SEC", "8")),
        max_retries=int(os.environ.get("BINANCE_HTTP_MAX_RETRIES", "4")),
        backoff_base_sec=float(os.environ.get("BINANCE_HTTP_BACKOFF_BASE_SEC", "0.5")),
        ws_stale_s=float(os.environ.get("WS_STALE_S", "15")),
        ws_gap_tolerance_s=float(os.environ.get("WS_GAP_TOLERANCE_S", "70")),
        trading_symbol=os.environ.get("TRADING_SYMBOL", "BTCUSDT").strip().upper(),
        stable_quotes=stable_quotes,
        universe_mode=universe_mode,
        curated_symbols=curated_symbols,
        max_symbols=max(1, int(os.environ.get("MAX_SYMBOLS", "2"))),
        base_allowlist=base_allowlist,
        quote_allowlist=quote_allowlist,
        curated_policy=curated_policy,
    )
    config.validate_policy()
    return config
