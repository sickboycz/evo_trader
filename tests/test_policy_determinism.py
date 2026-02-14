from engine_py.policy.policy_engine import PolicyConfig, choose_policy


def test_policy_determinism_and_tie_break() -> None:
    prev = PolicyConfig.default_policy()
    recent_metrics = {"gm": 0.0, "volatility": 0.0, "mdd": 0.0, "turnover": 0.0}
    roi = {"mu_R": 0.0, "mu_S": 0.0, "mu_E": 0.0, "mu_A": 0.0, "sigma_R": 0.0, "sigma_S": 0.0, "sigma_E": 0.0, "sigma_A": 0.0}

    cfg = PolicyConfig(inertia_lambda=0.0)
    a, reasons_a = choose_policy(prev, recent_metrics, roi, config=cfg)
    b, reasons_b = choose_policy(prev, recent_metrics, roi, config=cfg)

    assert a == b
    assert reasons_a == reasons_b
    assert a.tax_rate == 0.10
    assert a.risk_aversion == 1
    assert a.venture_cap == 0.02
    assert a.admission_strictness == 0.45
    assert a.split_tolerance == 0.25
