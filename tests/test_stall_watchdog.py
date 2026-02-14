from pathlib import Path

from engine_py.core.simcore import Engine


def test_stall_watchdog_freezes_when_ready_but_step_not_advancing(tmp_path: Path) -> None:
    now = {"t": 3_000.0}

    def fake_clock() -> float:
        return now["t"]

    engine = Engine(
        seed=13,
        mode="paper",
        clock=fake_clock,
        stall_s=30.0,
        ops_event_log_path=tmp_path / "ops_events.ndjson",
    )
    engine.update_market_data_status(
        {
            "ws_state": "HEALTHY",
            "staleness_s": 1.0,
            "last_kline_close_ts": "2026-01-01T00:01:00Z",
        }
    )
    _ = engine.tick_sim()
    assert engine.state.step == 1

    now["t"] += 31.0
    engine.update_market_data_status(
        {
            "ws_state": "HEALTHY",
            "staleness_s": 1.0,
            "last_kline_close_ts": "2026-01-01T00:01:00Z",
        }
    )
    stall_event = engine.tick_sim()

    assert stall_event["type"] == "ENGINE_FROZEN"
    assert engine.state.step == 1
    assert engine.state.execution_frozen is True
    assert engine.state.frozen_reason == "SIM_STALL"

    stall_incidents = [evt for evt in engine.state.events if evt.get("type") == "SIM_STALL"]
    assert len(stall_incidents) == 1
    payload = stall_incidents[0]["payload"]
    assert payload["last_sim_step"] == 1
    assert payload["last_sim_bar_close_ts"] == "2026-01-01T00:01:00Z"
    assert payload["last_market_bar_close_ts"] == "2026-01-01T00:01:00Z"
