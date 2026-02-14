from pathlib import Path

from engine_py.core.simcore import Engine


def test_engine_degraded_mode_clamps_trade_budget_and_exposure(tmp_path: Path) -> None:
    now = {"t": 6_000.0}

    def fake_clock() -> float:
        return now["t"]

    engine = Engine(
        seed=17,
        mode="paper",
        clock=fake_clock,
        strategy_hysteresis=0.0,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=1,
        degraded_exposure_cap=0.000001,
        degraded_trade_budget_factor=0.5,
        ops_event_log_path=tmp_path / "ops_events.ndjson",
    )

    engine.update_market_data_status(
        {
            "ws_state": "DEGRADED",
            "staleness_s": 20.0,
            "gaps_detected_5m": 1,
            "last_kline_close_ts": "2026-01-01T00:01:00Z",
            "instance_id": "binance-a",
            "status_seq": 1,
        }
    )
    _ = engine.tick_sim()
    now["t"] += 1.0
    engine.update_market_data_status(
        {
            "ws_state": "DEGRADED",
            "staleness_s": 20.0,
            "gaps_detected_5m": 1,
            "last_kline_close_ts": "2026-01-01T00:02:00Z",
            "instance_id": "binance-a",
            "status_seq": 2,
        }
    )
    _ = engine.tick_sim()

    trade_open_events = [evt for evt in engine.state.events if evt.get("type") == "FARM_TRADE_OPEN" and evt.get("payload", {}).get("status") == "accepted"]
    assert trade_open_events, "expected an accepted FARM_TRADE_OPEN in degraded mode"
    qty = float(trade_open_events[-1]["payload"]["qty"])

    assert engine.state.binance_feed_quality_state == "DEGRADED"
    assert qty < 0.01
    assert qty <= 0.005
