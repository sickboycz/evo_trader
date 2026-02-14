from engine_py.core.simcore import Engine


def test_admin_capacity_load_changes_maintenance_multiplier() -> None:
    engine = Engine(seed=307, market_data_gate_enabled=False, family_count=90, initial_population=500)

    engine._update_admin_capacity()
    high_load = engine.state.admin_load
    high_mult = engine.state.maintenance_multiplier

    engine.state.population_total = 120
    engine._update_admin_capacity()
    low_load = engine.state.admin_load
    low_mult = engine.state.maintenance_multiplier

    assert high_load > low_load
    assert high_mult >= low_mult
    assert low_mult >= 1.0
