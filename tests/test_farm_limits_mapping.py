from engine_py.policy.policy_engine import derived_farm_limits_for_risk


def test_farm_limits_mapping_matches_table() -> None:
    expected = {
        0: (1.00, 1.00, 1.00, 6, 0.15),
        1: (0.85, 0.80, 0.70, 5, 0.20),
        2: (0.70, 0.65, 0.50, 4, 0.25),
        3: (0.55, 0.50, 0.35, 3, 0.30),
        4: (0.40, 0.35, 0.25, 2, 0.35),
    }
    for rho, row in expected.items():
        limits = derived_farm_limits_for_risk(rho)
        assert (limits.core_cap, limits.adaptive_cap, limits.venture_cap, limits.core_trades, limits.hysteresis) == row
