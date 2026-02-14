from engine_py.core.simcore import Engine


def test_trade_count_matches_fill_events() -> None:
    engine = Engine(
        seed=59,
        market_data_gate_enabled=False,
        farm_flip_policy=True,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=1,
    )
    engine.run_steps(120)

    fills = [evt for evt in engine.state.events if evt.get("type") == "FARM_FILL"]
    assert engine.state.trades_total == len(fills)
    assert engine.state.trades_today == sum(int(farm.trades_today) for farm in engine.state.farms)
