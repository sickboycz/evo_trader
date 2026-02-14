from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from engine_py.charter_gate import check_charters
from engine_py.export.validate import validate_artifact_dir
from engine_py.ops_state import DEFAULT_STATE_PATH, load_state, save_state


class ControlPlaneState:
    def __init__(self, artifact_dir: Path, ops_state_path: Path | None = None) -> None:
        self.artifact_dir = artifact_dir
        self.ops_state_path = ops_state_path or DEFAULT_STATE_PATH

    def _load_ops(self) -> dict:
        return load_state(self.ops_state_path)

    def _load_json(self, path: Path, default: dict | list | str | None = None):
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default

    def _load_events(self, limit: int = 400) -> list[dict]:
        events_path = self.artifact_dir / "events.ndjson"
        if not events_path.exists():
            return []
        events: list[dict] = []
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return events[-limit:]

    @staticmethod
    def _latest_of_type(events: list[dict], event_type: str) -> dict | None:
        for event in reversed(events):
            if event.get("type") == event_type:
                return event
        return None

    def _drift_payload(self) -> dict:
        drift_report = self.artifact_dir / "drift_report.json"
        drift = self._load_json(
            drift_report,
            default={"go_live_state": "unknown", "paper_only": True, "reasons": ["missing_drift_report"]},
        )
        if not isinstance(drift, dict):
            return {"go_live_state": "unknown", "paper_only": True, "reasons": ["invalid_drift_report"]}
        return drift

    def pause(self) -> dict:
        state = self._load_ops()
        state["paused"] = True
        state["reason"] = "api_pause"
        return save_state(state, self.ops_state_path)

    def resume(self) -> dict:
        state = self._load_ops()
        state["paused"] = False
        state["reason"] = ""
        return save_state(state, self.ops_state_path)

    def switch_mode(self, mode: str) -> dict:
        if mode not in {"replay", "paper", "live"}:
            raise ValueError(f"invalid mode: {mode}")

        drift = self._drift_payload()
        if mode == "live" and bool(drift.get("paper_only", False)):
            raise ValueError("live mode blocked while drift gate is red")

        state = self._load_ops()
        state["mode"] = mode
        return save_state(state, self.ops_state_path)

    def status_payload(self) -> dict:
        ops_state = self._load_ops()
        drift = self._drift_payload()
        return {
            "mode": ops_state.get("mode", "replay"),
            "paused": bool(ops_state.get("paused", False)),
            "ops_reason": ops_state.get("reason", ""),
            "drift": drift,
            "go_live_state": drift.get("go_live_state", "unknown"),
            "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    def forecast_payload(self) -> dict:
        events = self._load_events()
        latest_tick = self._latest_of_type(events, "tick.close")
        latest_decision = self._latest_of_type(events, "COUNCIL_DECISION")
        drift = self._drift_payload()

        moodix = 0.5
        if latest_tick and isinstance(latest_tick.get("payload"), dict):
            moodix = float(latest_tick["payload"].get("moodix_score", 0.5))

        if drift.get("go_live_state") == "red":
            regime = "defensive"
            confidence = 0.9
            reason = "drift gate is red"
        elif moodix >= 0.66:
            regime = "favorable"
            confidence = 0.75
            reason = "moodix trend supportive"
        elif moodix >= 0.33:
            regime = "neutral"
            confidence = 0.62
            reason = "mixed moodix signal"
        else:
            regime = "defensive"
            confidence = 0.7
            reason = "moodix below risk threshold"

        if latest_decision and isinstance(latest_decision.get("payload"), dict):
            confidence = max(confidence, float(latest_decision["payload"].get("confidence", confidence)))

        return {
            "forecast": regime,
            "confidence": round(min(max(confidence, 0.0), 0.99), 3),
            "moodix_score": round(moodix, 4),
            "reason": reason,
        }

    def checklist_payload(self) -> dict:
        checks: list[dict] = []

        # Artifact contract check
        try:
            validate_artifact_dir(self.artifact_dir)
            checks.append({"name": "artifacts_valid", "ok": True, "detail": "schemas validated"})
        except Exception as exc:
            checks.append({"name": "artifacts_valid", "ok": False, "detail": str(exc)})

        # Charter contract check
        repo_root = Path(__file__).resolve().parents[1]
        charter_failures = check_charters(repo_root)
        checks.append(
            {
                "name": "charters_valid",
                "ok": len(charter_failures) == 0,
                "detail": "ok" if not charter_failures else "; ".join(charter_failures),
            }
        )

        # Runtime artifact presence
        runtime_files = ["events.ndjson", "frames.csv", "run_meta.json", "manifest.json", "drift_report.json"]
        missing = [name for name in runtime_files if not (self.artifact_dir / name).exists()]
        checks.append(
            {
                "name": "runtime_files_present",
                "ok": len(missing) == 0,
                "detail": "ok" if not missing else f"missing: {', '.join(missing)}",
            }
        )

        if all(item["ok"] for item in checks):
            state = "green"
        elif any(item["name"] == "artifacts_valid" and not item["ok"] for item in checks):
            state = "red"
        else:
            state = "yellow"

        return {"step": "global", "state": state, "checks": checks}

    def minutes_payload(self) -> dict:
        minutes_path = self.artifact_dir / "council_minutes.md"
        if minutes_path.exists():
            text = minutes_path.read_text(encoding="utf-8")
            return {"available": True, "minutes": text, "source": str(minutes_path)}

        events = self._load_events()
        council_events = [evt for evt in events if evt.get("type") in {"COUNCIL_MEETING", "COUNCIL_DECISION"}]
        if not council_events:
            return {"available": False, "minutes": "", "source": "none"}

        lines = ["# Council Minutes", ""]
        for event in council_events[-8:]:
            lines.append(f"- {event.get('type', 'UNKNOWN')} step={event.get('step', 0)}")
        return {"available": True, "minutes": "\n".join(lines) + "\n", "source": "events.ndjson"}

    def ask(self, question: str) -> dict:
        question_lc = question.lower().strip()
        if not question_lc:
            raise ValueError("empty question")

        status = self.status_payload()
        forecast = self.forecast_payload()
        checklist = self.checklist_payload()
        minutes = self.minutes_payload()
        digest = self._load_json(self.artifact_dir / "digest.json", default={})

        if "status" in question_lc or "mode" in question_lc:
            answer = (
                f"mode={status['mode']} paused={status['paused']} go_live={status['go_live_state']} "
                f"reason={status['ops_reason'] or 'none'}"
            )
            return {"answer": answer, "sources": ["ops_state", "drift_report"]}

        if "drift" in question_lc or "go-live" in question_lc or "golive" in question_lc:
            drift = status["drift"]
            answer = (
                f"go_live_state={drift.get('go_live_state', 'unknown')} "
                f"paper_only={drift.get('paper_only', True)} reasons={drift.get('reasons', [])}"
            )
            return {"answer": answer, "sources": ["drift_report"]}

        if "checklist" in question_lc or "ready" in question_lc:
            answer = f"checklist_state={checklist['state']}"
            return {"answer": answer, "sources": ["manifest", "charters", "schemas"]}

        if "minute" in question_lc or "council" in question_lc:
            excerpt = minutes["minutes"].splitlines()[:6]
            answer = " | ".join(excerpt) if excerpt else "no council minutes available"
            return {"answer": answer, "sources": [minutes["source"]]}

        digest_summary = ""
        if isinstance(digest, dict):
            digest_summary = str(digest.get("summary", ""))[:220]
        answer = (
            f"forecast={forecast['forecast']} confidence={forecast['confidence']} "
            f"moodix={forecast['moodix_score']}. "
            f"digest={digest_summary or 'unavailable'}"
        )
        return {"answer": answer, "sources": ["forecast", "digest", "minutes"]}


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

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            return payload if isinstance(payload, dict) else {}
        except json.JSONDecodeError:
            return {}

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/status":
            self._send_json(200, self.state.status_payload())
            return
        if self.path == "/forecast":
            self._send_json(200, self.state.forecast_payload())
            return
        if self.path == "/checklist":
            self._send_json(200, self.state.checklist_payload())
            return
        if self.path == "/minutes":
            self._send_json(200, self.state.minutes_payload())
            return
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/pause":
            ops = self.state.pause()
            self._send_json(200, {"paused": True, "mode": ops.get("mode", "replay")})
            return

        if self.path == "/resume":
            ops = self.state.resume()
            self._send_json(200, {"paused": False, "mode": ops.get("mode", "replay")})
            return

        if self.path.startswith("/switch-mode"):
            query = parse_qs(urlparse(self.path).query)
            payload = self._read_json_body()
            mode = payload.get("mode") or (query.get("mode") or [""])[0]
            try:
                ops = self.state.switch_mode(str(mode))
            except ValueError as exc:
                self._send_json(409, {"error": "mode_switch_blocked", "detail": str(exc)})
                return
            self._send_json(200, {"mode": ops["mode"], "paused": ops["paused"]})
            return

        if self.path == "/ask":
            payload = self._read_json_body()
            question = str(payload.get("q", "")).strip()
            if not question:
                self._send_json(400, {"error": "missing_question"})
                return
            try:
                self._send_json(200, self.state.ask(question))
            except ValueError as exc:
                self._send_json(400, {"error": "invalid_question", "detail": str(exc)})
            return

        self._send_json(404, {"error": "not_found"})


def serve(host: str, port: int, artifact_dir: Path, ops_state_path: Path | None = None) -> None:
    state = ControlPlaneState(artifact_dir=artifact_dir, ops_state_path=ops_state_path)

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
    parser.add_argument("--ops-state", default=str(DEFAULT_STATE_PATH))
    args = parser.parse_args()

    serve(args.host, args.port, Path(args.artifact_dir), Path(args.ops_state))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
