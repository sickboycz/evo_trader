from engine_py.core.simcore import Engine


def test_symbol_drop_event_emitted_for_stale_noncore() -> None:
    engine = Engine(
        seed=503,
        mode="paper",
        market_data_gate_enabled=True,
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
                "SOLUSDT": {"ws_state": "DOWN", "staleness_s": None, "gaps_detected_5m": 5, "last_kline_close_ts": "2026-01-01T00:00:00Z"},
            },
        }
    )

    incidents = [evt for evt in engine.state.events if evt.get("type") == "SYMBOL_DISABLED_STALE"]
    assert incidents
    assert incidents[-1].get("payload", {}).get("symbol") == "SOLUSDT"
    assert "SOLUSDT" in engine.state.disabled_symbols
