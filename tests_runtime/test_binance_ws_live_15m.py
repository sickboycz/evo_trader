from __future__ import annotations

import os
import time

import pytest

from sidecars.binance.app import BinanceWSStream
from sidecars.binance.config import from_env


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_BINANCE_WS_TESTS", "0") != "1",
    reason="set RUN_LIVE_BINANCE_WS_TESTS=1 to enable live Binance websocket runtime tests",
)


def test_binance_ws_live_liveness_window() -> None:
    config = from_env("config/runtime.env")
    symbol = os.environ.get("BINANCE_LIVE_TEST_SYMBOL", "BTCUSDT")
    interval = os.environ.get("BINANCE_LIVE_TEST_INTERVAL", "1m")
    duration_minutes = int(os.environ.get("BINANCE_LIVE_TEST_MINUTES", "15"))
    max_allowed_gaps = int(os.environ.get("BINANCE_LIVE_TEST_MAX_GAPS", "2"))

    stream = BinanceWSStream(
        symbol=symbol,
        interval=interval,
        ws_base_url=config.ws_base_url,
        stale_s=config.ws_stale_s,
        gap_tolerance_s=config.ws_gap_tolerance_s,
    )
    stream.start_background()

    deadline = time.time() + (duration_minutes * 60)
    observed_bars = 0
    max_staleness = 0.0

    while time.time() < deadline:
        time.sleep(5)
        status = stream.status()
        bars_total = int(status.get("bars_received_total") or 0)
        observed_bars = max(observed_bars, bars_total)
        stale = status.get("staleness_s")
        if isinstance(stale, (int, float)):
            max_staleness = max(max_staleness, float(stale))

    snapshot = stream.status()
    assert observed_bars > 0
    assert snapshot.get("gaps_detected_total", 0) <= max_allowed_gaps
    assert max_staleness <= config.ws_stale_s
