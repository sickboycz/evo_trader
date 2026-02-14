from pathlib import Path

from engine_py.core.simcore import Engine


def test_engine_market_data_gate_compat_stale_then_recover(tmp_path: Path) -> None:
    now = {"t": 4_000.0}

    def fake_clock() -> float:
        return now["t"]

    engine = Engine(
        seed=7,
        mode="paper",
        clock=fake_clock,
        ops_event_log_path=tmp_path / "ops_events.ndjson",
    )

    engine.update_market_data_status({"ws_state": "STALE", "staleness_s": 60.0, "last_kline_close_ts": "2026-01-01T00:00:00Z"})
    _ = engine.tick_sim()
    assert engine.state.execution_frozen is True

    now["t"] += 1.0
    engine.update_market_data_status({"ws_state": "HEALTHY", "staleness_s": 1.0, "last_kline_close_ts": "2026-01-01T00:01:00Z"})
    _ = engine.tick_sim()
    assert engine.state.step == 1
    assert engine.state.execution_frozen is False
