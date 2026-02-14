from pathlib import Path

from engine_py.core.simcore import Engine


def test_feed_gate_freezes_step_and_emits_data_stale_once(tmp_path: Path) -> None:
    now = {"t": 1_000.0}

    def fake_clock() -> float:
        return now["t"]

    engine = Engine(
        seed=7,
        mode="paper",
        clock=fake_clock,
        ops_event_log_path=tmp_path / "ops_events.ndjson",
    )
    engine.update_market_data_status(
        {
            "ws_state": "STALE",
            "staleness_s": 48.0,
            "reconnects_total": 2,
            "gaps_detected_total": 1,
            "last_kline_close_ts": "2026-01-01T00:00:00Z",
        }
    )

    event_one = engine.tick_sim()
    now["t"] += 1.0
    event_two = engine.tick_sim()

    assert engine.state.step == 0
    assert engine.state.execution_frozen is True
    assert engine.state.frozen_reason == "DATA_STALE"
    assert engine.state.execution_enabled is False
    assert event_one["type"] == "ENGINE_FROZEN"
    assert event_two["type"] == "ENGINE_FROZEN"

    stale_events = [evt for evt in engine.state.events if evt.get("type") == "DATA_STALE"]
    assert len(stale_events) == 1
