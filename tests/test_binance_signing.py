import pytest

from sidecars.binance.client import BinanceRestClient, PolicyViolationError
from sidecars.binance.config import BinanceConfig


def test_market_data_only_blocks_private_endpoint_calls() -> None:
    config = BinanceConfig(
        venue_mode="market_data_only",
        execution_mode="local_paper",
        live_trading_enabled=False,
        binance_marketdata_only=True,
        api_base_url="https://api.binance.com",
        ws_base_url="wss://stream.binance.com:9443/ws",
        timeout_sec=1.0,
        max_retries=0,
        backoff_base_sec=0.01,
        ws_stale_s=15.0,
        ws_gap_tolerance_s=70.0,
        trading_symbol="BTCUSDT",
        stable_quotes=("USDT", "USDC"),
        universe_mode="btc_only",
        curated_symbols=(),
        max_symbols=2,
        base_allowlist=("BTC", "ETH"),
        quote_allowlist=("USDT", "USDC"),
        curated_policy="strict",
    )
    client = BinanceRestClient(config)

    with pytest.raises(PolicyViolationError):
        client._request("GET", "/api/v3/account")
