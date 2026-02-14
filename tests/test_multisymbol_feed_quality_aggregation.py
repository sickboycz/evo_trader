from engine_py.core.simcore import Engine


def test_non_core_stale_degrades_and_disables_symbol_without_freezing() -> None:
    now = {"t": 10000.0}

    def fake_clock() -> float:
        return now["t"]

    engine = Engine(
        seed=502,
        mode="paper",
        market_data_gate_enabled=True,
        clock=fake_clock,
        universe_mode="curated_list",
        curated_symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        max_symbols=3,
        initial_population=300,
    )

    engine.update_market_data_status(
        {
            "instance_id": "binance-a",
            "status_seq": 1,
            "symbols_available": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
            "symbol_status": {
                "BTCUSDT": {"ws_state": "HEALTHY", "staleness_s": 1.0, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:01:00Z"},
                "ETHUSDT": {"ws_state": "HEALTHY", "staleness_s": 1.0, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:01:00Z"},
                "SOLUSDT": {"ws_state": "STALE", "staleness_s": 80.0, "gaps_detected_5m": 4, "last_kline_close_ts": "2026-01-01T00:00:00Z"},
            },
        }
    )

    assert engine.state.binance_feed_quality_state == "DEGRADED"
    assert "SOLUSDT" in engine.state.disabled_symbols

    event = engine.tick_sim()
    assert event["type"] != "ENGINE_FROZEN"
    assert engine.state.execution_frozen is False
