from datetime import datetime, timezone
from pathlib import Path

from engine_py.market.binance_replay import BinanceReplayStream, KlineBar, align_1m_bars, cache_file_path


def test_cache_file_path() -> None:
    path = cache_file_path(Path("cache"), "btcusdt", "1m", "2026-02")
    assert str(path).endswith("cache/BTCUSDT/1m/2026-02.csv")


def test_align_1m_bars_inserts_gap() -> None:
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    bars = [
        KlineBar(ts=t0, open=1, high=1, low=1, close=1, volume=1),
        KlineBar(ts=t0.replace(minute=2), open=2, high=2, low=2, close=2, volume=2),
    ]

    aligned = align_1m_bars(bars)
    assert len(aligned) == 3
    assert aligned[1].is_gap is True


def test_replay_stream_deterministic_order() -> None:
    t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    bars = [KlineBar(ts=t0, open=1, high=1, low=1, close=1, volume=1)]
    stream1 = list(BinanceReplayStream(bars))
    stream2 = list(BinanceReplayStream(bars))
    assert stream1 == stream2
