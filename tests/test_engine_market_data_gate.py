from engine_py.core.simcore import Engine


def test_engine_freezes_execution_on_stale_feed_in_paper_mode() -> None:
    engine = Engine(seed=7, mode="paper")

    engine.update_market_data_status({"ws_state": "STALE", "staleness_s": 50.0, "reconnects_total": 3})
    engine.update_market_data_status({"ws_state": "STALE", "staleness_s": 52.0, "reconnects_total": 4})
    assert engine.state.execution_enabled is False

    stale_events = [evt for evt in engine.state.events if evt["type"] == "DATA_STALE"]
    assert len(stale_events) == 1

    engine.run_steps(4)
    trades_while_stale = [evt for evt in engine.state.events if evt["type"] == "TRADE"]
    assert len(trades_while_stale) == 0

    engine.update_market_data_status({"ws_state": "HEALTHY", "staleness_s": 1.0})
    assert engine.state.execution_enabled is True

    recovered = [evt for evt in engine.state.events if evt["type"] == "DATA_RECOVERED"]
    assert len(recovered) == 1

    engine.run_steps(8)
    trades_after_recovery = [evt for evt in engine.state.events if evt["type"] == "TRADE"]
    assert len(trades_after_recovery) >= 1
