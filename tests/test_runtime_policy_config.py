import pytest

from sidecars.binance.config import from_env


def test_runtime_policy_defaults(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=local_paper\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("VENUE_MODE", raising=False)
    monkeypatch.delenv("EXECUTION_MODE", raising=False)
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    monkeypatch.delenv("BINANCE_MARKETDATA_ONLY", raising=False)

    cfg = from_env(str(env))
    assert cfg.venue_mode == "market_data_only"
    assert cfg.execution_mode == "local_paper"
    assert cfg.live_trading_enabled is False
    assert cfg.binance_marketdata_only is True


def test_runtime_policy_rejects_broker_live_in_market_data_only(monkeypatch, tmp_path) -> None:
    env = tmp_path / "runtime.env"
    env.write_text(
        "VENUE_MODE=market_data_only\n"
        "EXECUTION_MODE=broker_live\n"
        "LIVE_TRADING_ENABLED=0\n"
        "BINANCE_MARKETDATA_ONLY=1\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("VENUE_MODE", raising=False)
    monkeypatch.delenv("EXECUTION_MODE", raising=False)
    monkeypatch.delenv("LIVE_TRADING_ENABLED", raising=False)
    monkeypatch.delenv("BINANCE_MARKETDATA_ONLY", raising=False)

    with pytest.raises(ValueError):
        from_env(str(env))
