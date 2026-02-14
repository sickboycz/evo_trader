from engine_py.core.simcore import Engine


def test_hysteresis_confirm_steps_block_non_persistent_signal() -> None:
    engine = Engine(
        seed=47,
        market_data_gate_enabled=False,
        farm_flip_policy=True,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=3,
    )
    engine.run_steps(60)

    fills = [evt for evt in engine.state.events if evt.get("type") == "FARM_FILL"]
    assert len(fills) == 0
