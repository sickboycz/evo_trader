from engine_py.council.council_policy_suggest import suggest_policy_adjustment
from engine_py.policy.policy_engine import PolicyConfig


def _grid_step(grid: tuple[float, ...], old: float, new: float) -> int:
    old_idx = min(range(len(grid)), key=lambda i: abs(grid[i] - old))
    new_idx = min(range(len(grid)), key=lambda i: abs(grid[i] - new))
    return abs(new_idx - old_idx)


def test_council_suggestions_bounded() -> None:
    cfg = PolicyConfig()
    prev = cfg.default_policy()
    metrics = {
        "max_drawdown": 0.20,
        "turnover_trades_per_day": 15.0,
        "fee_drag": 0.01,
        "food_security_index": 0.3,
        "data_degraded_count": 5,
    }
    suggestion = suggest_policy_adjustment(prev, metrics, policy_config=cfg)
    nxt = suggestion.suggested_policy

    assert abs(nxt.risk_aversion - prev.risk_aversion) <= 1
    assert _grid_step(cfg.venture_cap_grid, prev.venture_cap, nxt.venture_cap) <= 1
    assert _grid_step(cfg.tax_rate_grid, prev.tax_rate, nxt.tax_rate) <= 1
    assert _grid_step(cfg.admission_strictness_grid, prev.admission_strictness, nxt.admission_strictness) <= 1
    assert _grid_step(cfg.split_tolerance_grid, prev.split_tolerance, nxt.split_tolerance) <= 1
    l1 = (
        abs(nxt.budget_research - prev.budget_research)
        + abs(nxt.budget_scouting - prev.budget_scouting)
        + abs(nxt.budget_enforcement - prev.budget_enforcement)
        + abs(nxt.budget_automation - prev.budget_automation)
    )
    assert l1 <= 0.10 + 1e-9
    assert set(suggestion.reasons) >= {"DD_BREACH", "TURNOVER_HIGH", "FEE_DRAG_HIGH", "FOOD_SECURITY_LOW", "DATA_DEGRADED"}
