from sidecars.binance.app import WsLivenessConfig, WsLivenessTracker


def test_ws_liveness_transitions_by_staleness(monkeypatch) -> None:
    now = {"t": 1_000.0}

    def fake_time() -> float:
        return now["t"]

    monkeypatch.setattr("sidecars.binance.app.time.time", fake_time)

    tracker = WsLivenessTracker(interval="1m", config=WsLivenessConfig(stale_s=15.0, gap_tolerance_s=70.0))
    tracker.mark_connected()
    tracker.on_bar(close_ts_ms=1_000_000, is_closed=True)

    now["t"] = 1_010.0
    assert tracker.ws_state() == "HEALTHY"

    now["t"] = 1_016.0
    assert tracker.ws_state() == "DEGRADED"

    now["t"] = 1_046.0
    assert tracker.ws_state() == "STALE"

    tracker.mark_down()
    assert tracker.ws_state() == "DOWN"


def test_ws_liveness_gap_detection(monkeypatch) -> None:
    now = {"t": 2_000.0}

    def fake_time() -> float:
        return now["t"]

    monkeypatch.setattr("sidecars.binance.app.time.time", fake_time)

    tracker = WsLivenessTracker(interval="1m", config=WsLivenessConfig(stale_s=15.0, gap_tolerance_s=70.0))
    tracker.mark_connected()

    tracker.on_bar(close_ts_ms=1_000_000, is_closed=True)
    now["t"] = 2_001.0
    tracker.on_bar(close_ts_ms=1_180_000, is_closed=True)

    assert tracker.gaps_detected_total == 1
    assert tracker.ws_state() == "DEGRADED"
    snapshot = tracker.snapshot()
    assert snapshot["bars_received_total"] == 2
    assert snapshot["bars_received_5m"] == 2
