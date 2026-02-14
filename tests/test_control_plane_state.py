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
