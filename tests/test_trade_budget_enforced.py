from engine_py.core.simcore import Engine


def test_trade_budget_enforced_per_farm(monkeypatch) -> None:
    monkeypatch.setenv("CORE_TRADES_PER_DAY", "1")
    monkeypatch.setenv("ADAPTIVE_TRADES_PER_DAY", "1")
    monkeypatch.setenv("VENTURE_TRADES_PER_DAY", "1")

    engine = Engine(
        seed=43,
        market_data_gate_enabled=False,
        farm_flip_policy=True,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=1,
    )
    engine.run_steps(90)

    fills = [evt for evt in engine.state.events if evt.get("type") == "FARM_FILL"]
    fills_by_type: dict[str, int] = {}
    for event in fills:
        farm_type = str(event.get("payload", {}).get("farm_type", ""))
        fills_by_type[farm_type] = fills_by_type.get(farm_type, 0) + 1

    assert fills_by_type.get("CORE_BTC", 0) <= 1
    assert fills_by_type.get("ADAPTIVE", 0) <= 1
    assert fills_by_type.get("VENTURE", 0) <= 1

    exhausted = [evt for evt in engine.state.events if evt.get("type") == "FARM_BUDGET_EXHAUSTED"]
    assert exhausted
