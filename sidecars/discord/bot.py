from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path


def _post_json(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


class DiscordCouncilBot:
    def __init__(self, control_plane_url: str, mode: str, audit_path: Path) -> None:
        self.control_plane_url = control_plane_url.rstrip("/")
        self.mode = mode
        self.audit_path = audit_path
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)

    def _audit(self, actor: str, command: str, response: dict) -> None:
        ts = int(time.time())
        raw = f"{actor}|{command}|{ts}".encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        payload = {
            "ts": ts,
            "actor": actor,
            "command": command,
            "response": response,
            "hash": digest,
        }
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, sort_keys=True) + "\n")

    def handle_command(self, actor: str, command_line: str) -> dict:
        if not command_line.startswith("/"):
            reply = {"error": "invalid_command"}
            self._audit(actor, command_line, reply)
            return reply

        cmd, *rest = command_line.split(maxsplit=1)
        arg = rest[0] if rest else ""

        if self.mode in {"replay", "calibration"} and cmd in {"/ask"}:
            reply = {"error": "disabled_in_offline_mode"}
            self._audit(actor, command_line, reply)
            return reply

        try:
            if cmd == "/status":
                reply = _get_json(f"{self.control_plane_url}/status")
            elif cmd == "/forecast":
                reply = _get_json(f"{self.control_plane_url}/forecast")
            elif cmd == "/checklist":
                reply = _get_json(f"{self.control_plane_url}/checklist")
            elif cmd == "/minutes":
                reply = _get_json(f"{self.control_plane_url}/minutes")
            elif cmd == "/pause":
                reply = _post_json(f"{self.control_plane_url}/pause", {})
            elif cmd == "/resume":
                reply = _post_json(f"{self.control_plane_url}/resume", {})
            elif cmd == "/switchmode":
                mode = arg.strip().lower()
                if mode not in {"replay", "paper", "live"}:
                    reply = {"error": "invalid_mode", "detail": "use replay|paper|live"}
                else:
                    reply = _post_json(f"{self.control_plane_url}/switch-mode?mode={mode}", {})
            elif cmd == "/ask":
                if not arg.strip():
                    reply = {"error": "missing_question"}
                    self._audit(actor, command_line, reply)
                    return reply
                reply = _post_json(f"{self.control_plane_url}/ask", {"q": arg})
            else:
                reply = {"error": "unknown_command", "command": cmd}
        except urllib.error.URLError as exc:
            reply = {"error": "control_plane_unreachable", "detail": str(exc)}

        self._audit(actor, command_line, reply)
        return reply


def main() -> int:
    parser = argparse.ArgumentParser(description="Discord CouncilBot sidecar (mock command runner)")
    parser.add_argument("--control-plane", default="http://127.0.0.1:8090")
    parser.add_argument("--mode", default="forward", choices=["replay", "calibration", "forward"])
    parser.add_argument("--audit-out", default="outputs/discord/audit.ndjson")
    parser.add_argument("--commands-file")
    args = parser.parse_args()

    bot = DiscordCouncilBot(control_plane_url=args.control_plane, mode=args.mode, audit_path=Path(args.audit_out))

    if args.commands_file:
        commands = Path(args.commands_file).read_text(encoding="utf-8").splitlines()
    else:
        commands = ["/status", "/forecast", "/checklist", "/minutes", "/switchmode paper", "/pause", "/resume"]

    for line in commands:
        line = line.strip()
        if not line:
            continue
        response = bot.handle_command(actor="operator", command_line=line)
        print(json.dumps({"command": line, "response": response}, sort_keys=True))

    print(f"discord_bot_ok audit={args.audit_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
