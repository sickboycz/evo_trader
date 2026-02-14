import pytest

from sidecars.binance.config import from_env


def test_runtime_policy_defaults(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=local_paper\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n"
        "TRADING_SYMBOL=BTCUSDT\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("VENUE_MODE", raising=False)
    monkeypatch.delenv("EXECUTION_MODE", raising=False)
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    monkeypatch.delenv("BINANCE_MARKETDATA_ONLY", raising=False)
    monkeypatch.delenv("TRADING_SYMBOL", raising=False)
    monkeypatch.delenv("STABLECOIN_QUOTES", raising=False)

    cfg = from_env(str(env))
    assert cfg.venue_mode == "market_data_only"
    assert cfg.execution_mode == "local_paper"
    assert cfg.live_trading_enabled is False
    assert cfg.binance_marketdata_only is True
    assert cfg.trading_symbol == "BTCUSDT"


def test_runtime_policy_rejects_broker_live_in_market_data_only(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=broker_live\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n"
        "TRADING_SYMBOL=BTCUSDT\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("VENUE_MODE", raising=False)
    monkeypatch.delenv("EXECUTION_MODE", raising=False)
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    monkeypatch.delenv("BINANCE_MARKETDATA_ONLY", raising=False)
    monkeypatch.delenv("TRADING_SYMBOL", raising=False)
    monkeypatch.delenv("STABLECOIN_QUOTES", raising=False)

    with pytest.raises(ValueError):
        from_env(str(env))


def test_runtime_policy_rejects_non_btc_symbol(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=local_paper\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n"
        "TRADING_SYMBOL=ETHUSDT\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("VENUE_MODE", raising=False)
    monkeypatch.delenv("EXECUTION_MODE", raising=False)
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    monkeypatch.delenv("BINANCE_MARKETDATA_ONLY", raising=False)
    monkeypatch.delenv("TRADING_SYMBOL", raising=False)
    monkeypatch.delenv("STABLECOIN_QUOTES", raising=False)

    with pytest.raises(ValueError):
        from_env(str(env))


def test_runtime_policy_allows_eth_symbol_in_btc_eth_mode(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=local_paper\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n"
        "UNIVERSE_MODE=btc_eth\n"
        "MAX_SYMBOLS=2\n"
        "TRADING_SYMBOL=ETHUSDT\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("VENUE_MODE", raising=False)
    monkeypatch.delenv("EXECUTION_MODE", raising=False)
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    monkeypatch.delenv("BINANCE_MARKETDATA_ONLY", raising=False)
    monkeypatch.delenv("UNIVERSE_MODE", raising=False)
    monkeypatch.delenv("MAX_SYMBOLS", raising=False)
    monkeypatch.delenv("TRADING_SYMBOL", raising=False)
    monkeypatch.delenv("STABLECOIN_QUOTES", raising=False)

    cfg = from_env(str(env))
    assert cfg.universe_mode == "btc_eth"
    assert cfg.trading_symbol == "ETHUSDT"


def test_runtime_policy_curated_strict_rejects_non_allowlisted_base(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=local_paper\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n"
        "UNIVERSE_MODE=curated_list\n"
        "CURATED_POLICY=strict\n"
        "BASE_ALLOWLIST=BTC,ETH\n"
        "CURATED_SYMBOLS=BTCUSDT,DOGEUSDT\n"
        "TRADING_SYMBOL=BTCUSDT\n",
        encoding="utf-8",
    )
    for key in [
        "VENUE_MODE",
        "EXECUTION_MODE",
        "LIVE_TRADING_ENABLED",
        "BINANCE_MARKETDATA_ONLY",
        "UNIVERSE_MODE",
        "CURATED_POLICY",
        "BASE_ALLOWLIST",
        "CURATED_SYMBOLS",
        "TRADING_SYMBOL",
        "STABLECOIN_QUOTES",
    ]:
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(ValueError):
        from_env(str(env))


def test_runtime_policy_curated_permissive_allows_non_allowlisted_base(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=local_paper\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n"
        "UNIVERSE_MODE=curated_list\n"
        "CURATED_POLICY=permissive\n"
        "BASE_ALLOWLIST=BTC,ETH\n"
        "CURATED_SYMBOLS=BTCUSDT,DOGEUSDT\n"
        "TRADING_SYMBOL=BTCUSDT\n",
        encoding="utf-8",
    )
    for key in [
        "VENUE_MODE",
        "EXECUTION_MODE",
        "LIVE_TRADING_ENABLED",
        "BINANCE_MARKETDATA_ONLY",
        "UNIVERSE_MODE",
        "CURATED_POLICY",
        "BASE_ALLOWLIST",
        "CURATED_SYMBOLS",
        "TRADING_SYMBOL",
        "STABLECOIN_QUOTES",
    ]:
        monkeypatch.delenv(key, raising=False)

    cfg = from_env(str(env))
    assert cfg.universe_mode == "curated_list"
    assert "DOGEUSDT" in cfg.curated_symbols
