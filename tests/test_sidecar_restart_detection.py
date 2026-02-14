from pathlib import Path

from engine_py.core.simcore import Engine


def test_sidecar_instance_change_emits_restart_once(tmp_path: Path) -> None:
    now = {"t": 7_000.0}

    def fake_clock() -> float:
        return now["t"]

    engine = Engine(
        seed=19,
        mode="paper",
        clock=fake_clock,
        ops_event_log_path=tmp_path / "ops_events.ndjson",
    )

    engine.update_market_data_status(
        {
            "ws_state": "HEALTHY",
            "staleness_s": 1.0,
            "gaps_detected_5m": 0,
            "last_kline_close_ts": "2026-01-01T00:01:00Z",
            "instance_id": "binance-alpha",
            "started_at_ts": "2026-01-01T00:00:00Z",
            "status_seq": 10,
        }
    )
    now["t"] += 1.0
    engine.update_market_data_status(
        {
            "ws_state": "HEALTHY",
            "staleness_s": 1.0,
            "gaps_detected_5m": 0,
            "last_kline_close_ts": "2026-01-01T00:02:00Z",
            "instance_id": "binance-beta",
            "started_at_ts": "2026-01-01T00:01:00Z",
            "status_seq": 1,
        }
    )

    restart_events = [evt for evt in engine.state.events if evt.get("type") == "SIDECAR_RESTARTED"]
    assert len(restart_events) == 1
    assert engine.state.binance_restart_count == 1
    assert engine.state.binance_instance_id_last == "binance-beta"
