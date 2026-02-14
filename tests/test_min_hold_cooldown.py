from engine_py.core.simcore import Engine


def test_min_hold_and_cooldown_block_flip_flops() -> None:
    engine = Engine(
        seed=53,
        market_data_gate_enabled=False,
        farm_flip_policy=True,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=1,
        cooldown_min=45,
    )
    engine.run_steps(40)

    fills = [evt for evt in engine.state.events if evt.get("type") == "FARM_FILL"]
    fills_by_type: dict[str, int] = {}
    for event in fills:
        farm_type = str(event.get("payload", {}).get("farm_type", ""))
        fills_by_type[farm_type] = fills_by_type.get(farm_type, 0) + 1
    assert fills_by_type.get("CORE_BTC", 0) <= 1
    assert fills_by_type.get("ADAPTIVE", 0) <= 1
    assert fills_by_type.get("VENTURE", 0) <= 1

    blocked = [evt for evt in engine.state.events if evt.get("type") == "FARM_GATE_BLOCKED"]
    blocked_reasons = {evt.get("payload", {}).get("reason") for evt in blocked}
    assert "MIN_HOLD_ACTIVE" in blocked_reasons or "COOLDOWN_ACTIVE" in blocked_reasons
