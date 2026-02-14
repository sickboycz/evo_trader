from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


STATE_PATH = Path("outputs/ops/state.json")


def _load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {
        "mode": "replay",
        "paused": False,
        "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "reason": "",
    }


def _save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def cmd_start() -> int:
    state = _load_state()
    state["paused"] = False
    state["reason"] = ""
    _save_state(state)
    print("ops_start_ok")
    return 0


def cmd_stop() -> int:
    state = _load_state()
    state["paused"] = True
    state["reason"] = "stopped"
    _save_state(state)
    print("ops_stop_ok")
    return 0


def cmd_pause(reason: str) -> int:
    state = _load_state()
    state["paused"] = True
    state["reason"] = reason
    _save_state(state)
    print("ops_pause_ok")
    return 0


def cmd_resume() -> int:
    state = _load_state()
    state["paused"] = False
    state["reason"] = ""
    _save_state(state)
    print("ops_resume_ok")
    return 0


def cmd_switch_mode(mode: str) -> int:
    state = _load_state()
    state["mode"] = mode
    _save_state(state)
    print(f"ops_mode_ok mode={mode}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Ops control helper")
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    subparsers.add_parser("start")
    subparsers.add_parser("stop")

    pause_parser = subparsers.add_parser("pause")
    pause_parser.add_argument("--reason", default="manual_pause")

    subparsers.add_parser("resume")

    switch_parser = subparsers.add_parser("switch-mode")
    switch_parser.add_argument("--mode", required=True, choices=["replay", "paper", "live"])

    args = parser.parse_args()
    if args.cmd == "start":
        return cmd_start()
    if args.cmd == "stop":
        return cmd_stop()
    if args.cmd == "pause":
        return cmd_pause(args.reason)
    if args.cmd == "resume":
        return cmd_resume()
    if args.cmd == "switch-mode":
        return cmd_switch_mode(args.mode)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
