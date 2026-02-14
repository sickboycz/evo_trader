import csv
from pathlib import Path

from engine_py.core.simcore import Engine


def test_dual_curves_computation(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "dual_curves"
    engine = Engine(
        seed=71,
        market_data_gate_enabled=False,
        farm_flip_policy=True,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=1,
        artifact_dir=artifact_dir,
    )
    food_start = engine.state.food_total
    engine.run_steps(80)

    assert engine.state.nav_total == engine.state.sim_nav
    assert abs(engine.state.nav_total - sum(farm.nav for farm in engine.state.farms)) <= 1e-6
    assert engine.state.food_total == engine.state.food_reserve
    assert engine.state.food_total > food_start
    assert engine.state.food_security_index > 0.0

    fills = [evt for evt in engine.state.events if evt.get("type") == "FARM_FILL"]
    assert fills
    assert engine.state.total_fees_paid >= 0.0
    assert engine.state.total_slippage_paid >= 0.0

    metrics_step = artifact_dir / "metrics_step.csv"
    assert metrics_step.exists()
    with metrics_step.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows
    last = rows[-1]
    assert float(last["nav_total"]) == round(engine.state.nav_total, 6)
    assert float(last["food_total"]) == round(engine.state.food_total, 6)
