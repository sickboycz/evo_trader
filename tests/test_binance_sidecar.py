from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from sidecars.binance.app import (
    BinanceWSStream,
    MultiSymbolStream,
    RuntimeBar,
    SyntheticBarStream,
    build_ws_uri,
    load_bars_from_csv,
    parse_binance_ws_payload,
    parse_binance_ws_payload_details,
    parse_fault_inject,
    run_self_check,
)
from sidecars.binance.config import BinanceConfig


def test_synthetic_stream_is_deterministic() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    a = SyntheticBarStream("BTCUSDT", "1m", seed=11, start_ts=start, start_price=40000.0)
    b = SyntheticBarStream("BTCUSDT", "1m", seed=11, start_ts=start, start_price=40000.0)

    a_bars = [a.next_bar().to_dict() for _ in range(5)]
    b_bars = [b.next_bar().to_dict() for _ in range(5)]
    assert a_bars == b_bars


def test_load_bars_from_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "bars.csv"
    csv_path.write_text(
        "ts,open,high,low,close,volume,is_gap\n"
        "2026-01-01T00:00:00Z,1,2,0.5,1.5,10,false\n"
        "2026-01-01T00:01:00Z,1.5,2.1,1.4,2.0,12,false\n",
        encoding="utf-8",
    )
    bars = load_bars_from_csv(csv_path, symbol="BTCUSDT", interval="1m")
    assert len(bars) == 2
    assert bars[0].to_dict()["open"] == 1.0
    assert bars[1].to_dict()["close"] == 2.0


def test_build_ws_uri() -> None:
    uri = build_ws_uri("wss://stream.binance.com:9443/ws", "BTCUSDT", "1m")
    assert uri.endswith("/btcusdt@kline_1m")

    uri2 = build_ws_uri("wss://example/ws/{stream}", "ETHUSDT", "5m")
    assert uri2.endswith("/ethusdt@kline_5m")


def test_parse_binance_ws_payload() -> None:
    payload = {
        "e": "kline",
        "k": {
            "t": 1704067200000,
            "s": "BTCUSDT",
            "i": "1m",
            "o": "40000.0",
            "h": "40100.0",
            "l": "39900.0",
            "c": "40050.0",
            "v": "12.3",
        },
    }
    bar = parse_binance_ws_payload(payload, symbol="BTCUSDT", interval="1m")
    assert bar is not None
    assert bar.symbol == "BTCUSDT"
    assert bar.close == 40050.0


def test_ws_stream_ingest_payload() -> None:
    stream = BinanceWSStream("BTCUSDT", "1m", "wss://stream.binance.com:9443/ws")
    payload = {
        "k": {
            "t": 1704067200000,
            "s": "BTCUSDT",
            "i": "1m",
            "o": "40000.0",
            "h": "40100.0",
            "l": "39900.0",
            "c": "40050.0",
            "v": "12.3",
        }
    }
    stream.ingest_payload(payload)
    bar = stream.next_bar()
    assert bar.symbol == "BTCUSDT"
    assert bar.close == 40050.0
    status_one = stream.status()
    status_two = stream.status()
    assert isinstance(status_one["instance_id"], str)
    assert status_two["status_seq"] == status_one["status_seq"] + 1
    assert status_two["feed_quality_state"] in {"HEALTHY", "DEGRADED", "STALE", "DOWN"}
    assert "bars_received_5m" in status_two


def test_multisymbol_status_uses_worst_feed_quality() -> None:
    class _DummyStream:
        def __init__(self, symbol: str, state: str) -> None:
            self.symbol = symbol
            self._state = state

        def status(self) -> dict:
            return {
                "symbol": self.symbol,
                "feed_quality_state": self._state,
                "ws_state": self._state,
                "staleness_s": 1.0 if self._state == "HEALTHY" else 60.0,
                "gaps_detected_5m": 0 if self._state == "HEALTHY" else 4,
                "last_kline_close_ts": "2026-01-01T00:00:00Z",
                "reconnects_total": 0,
                "parse_errors_total": 0,
                "gaps_detected_total": 0,
            }

        def next_bar(self):
            return RuntimeBar(symbol=self.symbol, interval="1m", ts="2026-01-01T00:00:00Z", open=1.0, high=1.0, low=1.0, close=1.0, volume=1.0, is_gap=False)

    stream = MultiSymbolStream(
        symbols=["BTCUSDT", "ETHUSDT"],
        mode="synthetic",
        make_stream_for_symbol=lambda symbol: _DummyStream(symbol, "HEALTHY" if symbol == "BTCUSDT" else "STALE"),
    )
    status = stream.status()
    assert status["feed_quality_state"] == "STALE"
    assert set(status["symbol_status"].keys()) == {"BTCUSDT", "ETHUSDT"}


def test_parse_ws_closed_flag_string_false_is_not_treated_as_closed() -> None:
    payload = {
        "k": {
            "t": 1704067200000,
            "T": 1704067259999,
            "s": "BTCUSDT",
            "i": "1m",
            "o": "40000.0",
            "h": "40100.0",
            "l": "39900.0",
            "c": "40050.0",
            "v": "12.3",
            "x": "false",
        }
    }
    parsed = parse_binance_ws_payload_details(payload, symbol="BTCUSDT", interval="1m")
    assert parsed is not None
    assert parsed["is_closed"] is False


def test_self_check_market_data_only_without_api_keys(monkeypatch) -> None:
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
    args = SimpleNamespace(
        mode="ws",
        symbol="BTCUSDT",
        interval="1m",
        ws_base_url="",
        limit=1,
        ws_timeout_sec=3.0,
    )

    monkeypatch.setattr("sidecars.binance.app.BinanceRestClient.get_server_time", lambda _self: {"serverTime": 1234})
    monkeypatch.setattr("sidecars.binance.app.BinanceRestClient.get_exchange_info", lambda _self: {"symbols": []})

    def _fake_asyncio_run(coro):
        coro.close()
        return [{"is_closed": True}]

    monkeypatch.setattr("sidecars.binance.app.asyncio.run", _fake_asyncio_run)

    code, summary = run_self_check(args, config)
    assert code == 0
    assert summary["market_data_ready"] is True
    assert summary["trade_ready"] is False
    assert summary["trade_ready_reason"] == "policy_market_data_only"
    assert isinstance(summary["instance_id"], str)
    assert summary["checks"]["status_seq"]["ok"] is True


def test_fault_inject_parser_and_status() -> None:
    spec = parse_fault_inject("drop_symbol=SOLUSDT,delay_ms=5,disconnect_every_s=3,corrupt_payload_rate=0.25")
    assert spec["enabled"] is True
    assert "SOLUSDT" in spec["drop_symbols"]
    assert spec["delay_ms"] == 5

    stream = MultiSymbolStream(
        symbols=["BTCUSDT", "ETHUSDT", "SOLUSDT"],
        mode="synthetic",
        make_stream_for_symbol=lambda symbol: SyntheticBarStream(
            symbol=symbol,
            interval="1m",
            seed=13 + len(symbol),
            start_ts=datetime(2026, 1, 1, tzinfo=timezone.utc),
            start_price=40000.0 if symbol.startswith("BTC") else 2500.0,
        ),
        fault_inject=spec,
    )
    status = stream.status()
    assert status["fault_inject"]["enabled"] is True
    assert status["symbol_status"]["SOLUSDT"]["feed_quality_state"] == "STALE"
