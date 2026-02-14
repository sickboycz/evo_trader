from engine_py.core.simcore import Engine


def test_farm_budgets_reset_on_utc_day_boundary() -> None:
    engine = Engine(seed=41, market_data_gate_enabled=False)
    engine.state.step = (24 * 60) - 1
    engine.state.last_budget_reset_day = "2026-01-01"
    for farm in engine.state.farms:
        farm.trades_today = 3
        farm.budget_remaining = 0

    engine.tick_sim()

    reset_events = [evt for evt in engine.state.events if evt.get("type") == "FARM_BUDGET_RESET"]
    assert len(reset_events) == 3
    for farm in engine.state.farms:
        assert farm.trades_today == 0
        assert farm.budget_remaining == farm.daily_trade_budget
    assert engine.state.last_budget_reset_day == "2026-01-02"
