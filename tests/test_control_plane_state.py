from pathlib import Path

from engine_py.control_plane import ControlPlaneState


def test_control_plane_reads_ops_state(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "drift_report.json").write_text(
        '{"go_live_state":"yellow","paper_only":false,"reasons":["watch"],"metrics":{}}',
        encoding="utf-8",
    )

    ops_state = tmp_path / "state.json"
    state = ControlPlaneState(artifact_dir=artifact_dir, ops_state_path=ops_state)
    state.switch_mode("paper")
    state.pause()

    payload = state.status_payload()
    assert payload["mode"] == "paper"
    assert payload["paused"] is True
    assert payload["go_live_state"] == "yellow"

    state.resume()
    payload = state.status_payload()
    assert payload["paused"] is False


def test_control_plane_forecast_and_ask(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "drift_report.json").write_text(
        '{"go_live_state":"green","paper_only":false,"reasons":[],"metrics":{"js_divergence":0.01,"psi":0.02,"correlation_drift":0.03}}',
        encoding="utf-8",
    )
    (artifact_dir / "events.ndjson").write_text(
        "\n".join(
            [
                '{"type":"tick.close","ts":"2026-01-01T00:01:00Z","step":1,"payload":{"moodix_score":0.8}}',
                '{"type":"COUNCIL_DECISION","ts":"2026-01-01T00:01:00Z","step":1,"payload":{"confidence":0.91}}',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (artifact_dir / "digest.json").write_text('{"summary":"Digest summary text"}', encoding="utf-8")

    ops_state = tmp_path / "state.json"
    state = ControlPlaneState(artifact_dir=artifact_dir, ops_state_path=ops_state)

    forecast = state.forecast_payload()
    assert forecast["forecast"] in {"favorable", "neutral", "defensive"}
    assert forecast["confidence"] >= 0.75

    ask = state.ask("what is the status?")
    assert "mode=" in ask["answer"]


def test_switch_mode_live_blocked_on_red_drift(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "drift_report.json").write_text(
        '{"go_live_state":"red","paper_only":true,"reasons":["regime_jsd"],"metrics":{}}',
        encoding="utf-8",
    )
    state = ControlPlaneState(artifact_dir=artifact_dir, ops_state_path=tmp_path / "state.json")
    try:
        state.switch_mode("live")
    except ValueError as exc:
        assert "blocked" in str(exc)
    else:
        raise AssertionError("Expected live mode to be blocked")
