from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class ControlPlaneState:
    def __init__(self, artifact_dir: Path) -> None:
        self.artifact_dir = artifact_dir
        self.paused = False

    def status_payload(self) -> dict:
        drift_report = self.artifact_dir / "drift_report.json"
        drift = {"go_live_state": "unknown", "paper_only": True, "reasons": ["missing_drift_report"]}
        if drift_report.exists():
            drift = json.loads(drift_report.read_text(encoding="utf-8"))
        return {
            "mode": "replay",
            "paused": self.paused,
            "drift": drift,
            "go_live_state": drift.get("go_live_state", "unknown"),
        }


class ControlPlaneHandler(BaseHTTPRequestHandler):
    state: ControlPlaneState

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/status":
            self._send_json(200, self.state.status_payload())
            return
        if self.path == "/forecast":
            self._send_json(200, {"forecast": "neutral"})
            return
        if self.path == "/checklist":
            self._send_json(200, {"step": "global", "state": "green"})
            return
        if self.path == "/minutes":
            minutes_path = self.state.artifact_dir / "council_minutes.md"
            if minutes_path.exists():
                self._send_json(200, {"minutes": minutes_path.read_text(encoding="utf-8")})
            else:
                self._send_json(200, {"minutes": "none"})
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/pause":
            self.state.paused = True
            self._send_json(200, {"paused": True})
            return
        if self.path == "/resume":
            self.state.paused = False
            self._send_json(200, {"paused": False})
            return
        if self.path == "/ask":
            self._send_json(200, {"answer": "offline mode: advisory only"})
            return
        self._send_json(404, {"error": "not_found"})


def serve(host: str, port: int, artifact_dir: Path) -> None:
    state = ControlPlaneState(artifact_dir=artifact_dir)

    class Handler(ControlPlaneHandler):
        pass

    Handler.state = state
    server = HTTPServer((host, port), Handler)
    print(f"control_plane_listening=http://{host}:{port}")
    server.serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local engine control-plane server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8090, type=int)
    parser.add_argument("--artifact-dir", default="outputs/smoke_replay")
    args = parser.parse_args()

    serve(args.host, args.port, Path(args.artifact_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
