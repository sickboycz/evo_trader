from pathlib import Path

from engine_py.ops_state import load_state, save_state, set_mode, set_paused


def test_ops_state_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    initial = load_state(path)
    assert initial["mode"] == "replay"
    assert initial["paused"] is False

    set_paused(True, reason="test", path=path)
    paused = load_state(path)
    assert paused["paused"] is True
    assert paused["reason"] == "test"

    set_mode("paper", path=path)
    mode_switched = load_state(path)
    assert mode_switched["mode"] == "paper"

    saved = save_state(mode_switched, path=path)
    assert saved["updated_at"].endswith("Z")
