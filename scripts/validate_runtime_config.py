from __future__ import annotations

import argparse
import os
from pathlib import Path

from engine_py.policy.symbols import (
    CURATED_POLICY_STRICT,
    DEFAULT_CURATED_BASE_ALLOWLIST,
    parse_allowlist,
    parse_stable_quotes,
    parse_symbol_list,
    validate_btc_stable_symbol,
    validate_symbol_for_curated_policy,
    validate_stable_symbol_with_allowlist,
)

PROFILE_REQUIRED_KEYS = {
    "full": [
        "VENUE_MODE",
        "EXECUTION_MODE",
        "LIVE_TRADING_ENABLED",
        "BINANCE_MARKETDATA_ONLY",
        "TRADING_SYMBOL",
        "EMAIL_IMAP_HOST",
        "EMAIL_IMAP_USER",
        "EMAIL_IMAP_PASSWORD",
        "DISCORD_BOT_TOKEN",
        "DISCORD_GUILD_ID",
        "DISCORD_CHANNEL_ID",
        "IBKR_HOST",
        "IBKR_PORT",
        "IBKR_CLIENT_ID",
        "BINANCE_API_BASE_URL",
        "BINANCE_WS_BASE_URL",
    ],
    "binance-only": [
        "VENUE_MODE",
        "EXECUTION_MODE",
        "LIVE_TRADING_ENABLED",
        "BINANCE_MARKETDATA_ONLY",
        "TRADING_SYMBOL",
        "BINANCE_API_BASE_URL",
        "BINANCE_WS_BASE_URL",
    ],
}


def _is_placeholder(value: str) -> bool:
    v = value.strip().lower()
    return v in {"", "replace_me", "changeme", "example", "null", "none"}


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "on"}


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


def _validate_policy() -> list[str]:
    errors: list[str] = []
    venue_mode = os.environ.get("VENUE_MODE", "market_data_only").strip()
    execution_mode = os.environ.get("EXECUTION_MODE", "local_paper").strip()
    live = _parse_bool(os.environ.get("LIVE_TRADING_ENABLED", "0"))
    market_data_only = _parse_bool(os.environ.get("BINANCE_MARKETDATA_ONLY", "1"))
    trading_symbol = os.environ.get("TRADING_SYMBOL", "BTCUSDT").strip()
    stable_quotes_raw = os.environ.get("STABLECOIN_QUOTES", "")
    universe_mode = os.environ.get("UNIVERSE_MODE", "btc_only").strip().lower()
    curated_raw = os.environ.get("CURATED_SYMBOLS", "")
    max_symbols = int(os.environ.get("MAX_SYMBOLS", "2"))
    quote_allowlist_raw = os.environ.get("QUOTE_ALLOWLIST", stable_quotes_raw)
    base_allowlist_raw = os.environ.get("BASE_ALLOWLIST", "")
    curated_policy = os.environ.get("CURATED_POLICY", CURATED_POLICY_STRICT).strip().lower()

    if venue_mode not in {"market_data_only", "broker_trade"}:
        errors.append("VENUE_MODE must be market_data_only|broker_trade")
    if execution_mode not in {"local_paper", "broker_paper", "broker_live"}:
        errors.append("EXECUTION_MODE must be local_paper|broker_paper|broker_live")

    if venue_mode == "market_data_only":
        if execution_mode != "local_paper":
            errors.append("EXECUTION_MODE must be local_paper when VENUE_MODE=market_data_only")
        if not market_data_only:
            errors.append("BINANCE_MARKETDATA_ONLY must be 1 when VENUE_MODE=market_data_only")
        try:
            stable_quotes = parse_stable_quotes(stable_quotes_raw)
            quote_allowlist = parse_stable_quotes(quote_allowlist_raw)
            base_allowlist = parse_allowlist(base_allowlist_raw, fallback=DEFAULT_CURATED_BASE_ALLOWLIST)
            if universe_mode == "btc_only":
                validate_btc_stable_symbol(trading_symbol, quote_allowlist)
            elif universe_mode in {"btc_eth", "curated_list"}:
                validate_symbol_for_curated_policy(
                    trading_symbol,
                    stable_quotes=quote_allowlist,
                    base_allowlist=base_allowlist,
                    curated_policy=curated_policy,
                )
                if universe_mode == "btc_eth":
                    validate_stable_symbol_with_allowlist(
                        trading_symbol,
                        stable_quotes=quote_allowlist,
                        base_allowlist=("BTC", "ETH"),
                    )
                curated_symbols = parse_symbol_list(
                    curated_raw,
                    stable_quotes=quote_allowlist,
                    base_allowlist=base_allowlist,
                    curated_policy=curated_policy,
                )
                if universe_mode == "curated_list" and not curated_symbols:
                    errors.append("CURATED_SYMBOLS must be set when UNIVERSE_MODE=curated_list")
            else:
                errors.append("UNIVERSE_MODE must be btc_only|btc_eth|curated_list")
        except ValueError as exc:
            errors.append(str(exc))
        if curated_policy not in {"strict", "permissive"}:
            errors.append("CURATED_POLICY must be strict|permissive")
        if max_symbols < 1:
            errors.append("MAX_SYMBOLS must be >= 1")

    if live:
        errors.append("LIVE_TRADING_ENABLED must be 0 in this cycle")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate runtime credential/config env values")
    parser.add_argument("--env-file", default="config/runtime.env")
    parser.add_argument("--strict", action="store_true", help="exit non-zero if any required key is missing")
    parser.add_argument("--profile", default="binance-only", choices=["binance-only", "full"])
    args = parser.parse_args()

    load_env_file(Path(args.env_file))

    missing: list[str] = []
    for key in PROFILE_REQUIRED_KEYS[args.profile]:
        value = os.environ.get(key, "")
        if _is_placeholder(value):
            missing.append(key)

    policy_errors = _validate_policy()

    if missing:
        print("runtime_config_missing=" + ",".join(missing))
    if policy_errors:
        print("runtime_config_policy_errors=" + ";".join(policy_errors))

    if missing or policy_errors:
        return 1 if args.strict else 0

    print("runtime_config_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
