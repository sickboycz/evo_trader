from datetime import datetime, timezone
from pathlib import Path

from sidecars.binance.app import (
    BinanceWSStream,
    SyntheticBarStream,
    build_ws_uri,
    load_bars_from_csv,
    parse_binance_ws_payload,
)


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
