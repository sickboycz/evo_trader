from engine_py.policy.policy_engine import (
    PolicyConfig,
    apply_delta_constraints,
    choose_policy,
    policy_within_bounds,
)


def test_policy_bounds() -> None:
    cfg = PolicyConfig()
    prev = cfg.default_policy()
    recent_metrics = {
        "gm": 0.03,
        "volatility": 0.12,
        "mdd": 0.06,
        "turnover": 4.0,
    }
    roi = {
        "mu_R": 0.2,
        "mu_S": 0.15,
        "mu_E": 0.1,
        "mu_A": 0.08,
        "sigma_R": 0.1,
        "sigma_S": 0.1,
        "sigma_E": 0.1,
        "sigma_A": 0.1,
        "kappa_u": 0.35,
    }
    selected, _reasons = choose_policy(prev, recent_metrics, roi, config=cfg)
    selected = apply_delta_constraints(prev, selected, cfg)

    assert policy_within_bounds(selected, cfg)
    assert abs(selected.budget_sum() - 1.0) <= 1e-6
    old_tax_idx = min(range(len(cfg.tax_rate_grid)), key=lambda i: abs(cfg.tax_rate_grid[i] - prev.tax_rate))
    new_tax_idx = min(range(len(cfg.tax_rate_grid)), key=lambda i: abs(cfg.tax_rate_grid[i] - selected.tax_rate))
    assert abs(new_tax_idx - old_tax_idx) <= cfg.tax_step
    assert abs(selected.risk_aversion - prev.risk_aversion) <= 1
    assert selected.budget_research <= 0.4
    assert selected.budget_scouting <= 0.4
    assert selected.budget_enforcement <= 0.4
    assert selected.budget_automation <= 0.4
    assert abs(selected.budget_research - prev.budget_research) + abs(selected.budget_scouting - prev.budget_scouting) + abs(
        selected.budget_enforcement - prev.budget_enforcement
    ) + abs(selected.budget_automation - prev.budget_automation) <= 0.10 + 1e-9
