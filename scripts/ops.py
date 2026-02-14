from __future__ import annotations

import argparse
from pathlib import Path

from engine_py.ops_state import set_mode, set_paused


def cmd_start() -> int:
    set_paused(False, reason="")
    print("ops_start_ok")
    return 0


def cmd_stop() -> int:
    set_paused(True, reason="stopped")
    print("ops_stop_ok")
    return 0


def cmd_pause(reason: str) -> int:
    set_paused(True, reason=reason)
    print("ops_pause_ok")
    return 0


def cmd_resume() -> int:
    set_paused(False, reason="")
    print("ops_resume_ok")
    return 0


def cmd_switch_mode(mode: str) -> int:
    set_mode(mode)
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
