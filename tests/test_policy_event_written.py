import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from engine_py.core.simcore import Engine, EngineConfig


def test_policy_event_written_and_artifact_validates(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "policy_artifacts"
    engine = Engine(
        seed=83,
        config=EngineConfig(sim_tick_minutes=60, generation_interval_minutes=1, council_interval_minutes=24),
        market_data_gate_enabled=False,
        artifact_dir=artifact_dir,
    )
    engine.run_steps(2)

    policy_events = [evt for evt in engine.state.events if evt.get("type") == "POLICY_SET"]
    assert policy_events

    policy_dir = artifact_dir / "policy_decisions"
    files = sorted(policy_dir.glob("policy_decision_*_policy_engine.json"))
    assert files

    payload = json.loads(files[-1].read_text(encoding="utf-8"))
    schema = json.loads(Path("protocol/schemas/policy_decision.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(payload), key=lambda err: list(err.path))
    assert not errors
