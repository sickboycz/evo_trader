from engine_py.core.simcore import Engine


def test_engine_bootstrap_policy_preset(monkeypatch) -> None:
    monkeypatch.setenv("POLICY_PRESET_ID", "CONSERVATIVE")
    engine = Engine(seed=97, market_data_gate_enabled=False)

    policy = engine.state.policy_current
    assert policy["tax_rate"] == 0.08
    assert policy["risk_aversion"] == 4
    assert policy["venture_cap"] == 0.02
    assert abs(
        float(policy["budget_research"])
        + float(policy["budget_scouting"])
        + float(policy["budget_enforcement"])
        + float(policy["budget_automation"])
        - 1.0
    ) <= 1e-6
    assert engine.state.policy_reasons == ["DEFAULT_POLICY"]
