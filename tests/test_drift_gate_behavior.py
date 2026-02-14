from engine_py.core.simcore import Engine


def test_red_drift_gate_clamps_venture_and_tightens_risk_bounded() -> None:
    engine = Engine(seed=305, market_data_gate_enabled=False)
    engine.state.drift_state = "RED"
    engine.state.drift_symbol_states = {"BTCUSDT": "RED", "ETHUSDT": "YELLOW"}
    start_risk = engine._policy_current.risk_aversion

    engine._apply_drift_gate_overrides()

    venture = next(farm for farm in engine.state.farms if farm.farm_type == "VENTURE")
    assert engine._policy_current.risk_aversion == min(4, start_risk + 1)
    assert abs(engine._policy_current.venture_cap - 0.02) < 1e-9
    assert venture.daily_trade_budget == 0
    assert venture.budget_remaining == 0

    # Repeat should stay bounded.
    for _ in range(10):
        engine._apply_drift_gate_overrides()
    assert 0 <= engine._policy_current.risk_aversion <= 4
