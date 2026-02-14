import json
from pathlib import Path

from engine_py.core.simcore import Engine, EngineConfig


def test_council_daily_trigger_once_per_day_with_bounded_decisions(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "council_daily"
    engine = Engine(
        seed=73,
        config=EngineConfig(sim_tick_minutes=720, generation_interval_minutes=1, council_interval_minutes=24),
        market_data_gate_enabled=False,
        farm_flip_policy=True,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=1,
        artifact_dir=artifact_dir,
        council_autopilot=False,
    )
    engine.run_steps(4)

    meetings = [evt for evt in engine.state.events if evt.get("type") == "COUNCIL_MEETING"]
    decisions = [evt for evt in engine.state.events if evt.get("type") == "COUNCIL_DECISION"]
    assert len(meetings) == 2
    assert len(decisions) == 2
    meeting_days = {str(evt.get("payload", {}).get("day", "")) for evt in meetings}
    assert meeting_days == {"2026-01-01", "2026-01-02"}

    council_dir = artifact_dir / "council"
    md_day1 = council_dir / "minutes_2026-01-01.md"
    md_day2 = council_dir / "minutes_2026-01-02.md"
    json_day1 = council_dir / "minutes_2026-01-01.json"
    json_day2 = council_dir / "minutes_2026-01-02.json"
    assert md_day1.exists()
    assert md_day2.exists()
    assert json_day1.exists()
    assert json_day2.exists()

    data = json.loads(json_day1.read_text(encoding="utf-8"))
    assert data["advisory_only"] is True
    assert 0.02 <= float(data["venture_weight_to"]) <= 0.08
    assert int(data["budget_recommendation"]["CORE_BTC"]) <= 4
    assert int(data["budget_recommendation"]["ADAPTIVE"]) <= 6
    assert int(data["budget_recommendation"]["VENTURE"]) <= 10
