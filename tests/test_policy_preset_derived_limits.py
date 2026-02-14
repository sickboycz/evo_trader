import csv
from pathlib import Path

from engine_py.policy import derived_farm_limits_for_risk, load_policy_presets, suggested_trade_budgets_from_core


def test_policy_preset_derived_limits_table_matches_engine_mapping() -> None:
    csv_path = Path("docs/policy/policy_preset_derived_limits.csv")
    assert csv_path.exists()
    presets = load_policy_presets()
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    assert rows
    for row in rows:
        preset_id = str(row["preset_id"]).strip().upper()
        assert preset_id in presets
        preset = presets[preset_id]
        rho = int(row["risk_aversion_rho"])
        assert int(preset.policy.risk_aversion) == rho
        derived = derived_farm_limits_for_risk(rho)
        assert abs(float(row["core_exposure_cap"]) - float(derived.core_cap)) <= 1e-9
        assert abs(float(row["adaptive_exposure_cap"]) - float(derived.adaptive_cap)) <= 1e-9
        assert abs(float(row["venture_exposure_cap"]) - float(derived.venture_cap)) <= 1e-9
        assert abs(float(row["hysteresis_delta"]) - float(derived.hysteresis)) <= 1e-9
        assert int(row["core_trades_per_day"]) == int(derived.core_trades)
        adaptive_budget, venture_budget = suggested_trade_budgets_from_core(int(derived.core_trades))
        assert int(row["adaptive_trades_per_day_suggested"]) == adaptive_budget
        assert int(row["venture_trades_per_day_suggested"]) == venture_budget
