import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from sidecars.discord.bot import DiscordCouncilBot


class _MockControlPlaneHandler(BaseHTTPRequestHandler):
    mode = "replay"
    paused = False

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _send(self, payload: dict, code: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/status":
            self._send({"mode": self.mode, "paused": self.paused, "go_live_state": "green", "drift": {}})
        elif self.path == "/forecast":
            self._send({"forecast": "neutral", "confidence": 0.7})
        elif self.path == "/checklist":
            self._send({"step": "global", "state": "green"})
        elif self.path == "/minutes":
            self._send({"available": True, "minutes": "ok"})
        else:
            self._send({"error": "not_found"}, code=404)

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/pause":
            _MockControlPlaneHandler.paused = True
            self._send({"paused": True, "mode": _MockControlPlaneHandler.mode})
            return
        if self.path == "/resume":
            _MockControlPlaneHandler.paused = False
            self._send({"paused": False, "mode": _MockControlPlaneHandler.mode})
            return
        if self.path.startswith("/switch-mode"):
            if "mode=paper" in self.path:
                _MockControlPlaneHandler.mode = "paper"
            elif "mode=replay" in self.path:
                _MockControlPlaneHandler.mode = "replay"
            self._send({"mode": _MockControlPlaneHandler.mode, "paused": _MockControlPlaneHandler.paused})
            return
        if self.path == "/ask":
            self._send({"answer": "ok", "sources": ["mock"]})
            return
        self._send({"error": "not_found"}, code=404)


def _start_server() -> tuple[HTTPServer, str]:
    server = HTTPServer(("127.0.0.1", 0), _MockControlPlaneHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    return server, url


def test_discord_forward_runtime_commands(tmp_path: Path) -> None:
    server, url = _start_server()
    try:
        bot = DiscordCouncilBot(url, mode="forward", audit_path=tmp_path / "audit.ndjson")
        assert bot.handle_command("u", "/status")["mode"] == "replay"
        assert bot.handle_command("u", "/switchmode paper")["mode"] == "paper"
        assert bot.handle_command("u", "/ask what now?")["answer"] == "ok"
        assert bot.handle_command("u", "/pause")["paused"] is True
        assert bot.handle_command("u", "/resume")["paused"] is False
    finally:
        server.shutdown()
        server.server_close()
