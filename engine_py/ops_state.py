from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_STATE_PATH = Path("outputs/ops/state.json")


def default_state() -> dict:
    return {
        "mode": "replay",
        "paused": False,
        "reason": "",
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def load_state(path: Path | None = None) -> dict:
    state_path = path or DEFAULT_STATE_PATH
    if state_path.exists():
        return json.loads(state_path.read_text(encoding="utf-8"))
    return default_state()


def save_state(state: dict, path: Path | None = None) -> dict:
    state_path = path or DEFAULT_STATE_PATH
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(state)
    payload["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    state_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def set_paused(paused: bool, reason: str = "", path: Path | None = None) -> dict:
    state = load_state(path)
    state["paused"] = paused
    state["reason"] = reason
    return save_state(state, path)


def set_mode(mode: str, path: Path | None = None) -> dict:
    state = load_state(path)
    state["mode"] = mode
    return save_state(state, path)
