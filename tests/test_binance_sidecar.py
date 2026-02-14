from datetime import datetime, timezone
from pathlib import Path

from sidecars.binance.app import SyntheticBarStream, load_bars_from_csv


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
