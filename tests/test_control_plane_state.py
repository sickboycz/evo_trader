import json
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer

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


def test_status_includes_binance_and_emits_single_data_stale_per_incident(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "drift_report.json").write_text(
        '{"go_live_state":"green","paper_only":false,"reasons":[],"metrics":{}}',
        encoding="utf-8",
    )
    (artifact_dir / "events.ndjson").write_text("", encoding="utf-8")

    ws_payload = {
        "instance_id": "binance-a",
        "started_at_ts": "2026-01-01T00:00:00Z",
        "status_seq": 1,
        "ws_state": "STALE",
        "staleness_s": 48.2,
        "reconnects_total": 2,
        "gaps_detected_total": 1,
        "gaps_detected_5m": 1,
        "bars_received_5m": 5,
        "last_kline_close_ts": "2026-01-01T00:00:00Z",
    }

    class _BinanceStatusHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

        def do_GET(self) -> None:  # noqa: N802
            body = json.dumps(ws_payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), _BinanceStatusHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/status"
        state = ControlPlaneState(
            artifact_dir=artifact_dir,
            ops_state_path=tmp_path / "state.json",
            binance_status_url=url,
        )
        state.switch_mode("paper")

        status = state.status_payload()
        assert status["binance"]["ws_state"] == "STALE"
        assert status["market_data_ready"] is False
        assert status["execution_frozen"] is True
        assert status["frozen_reason"] == "DATA_STALE"
        assert status["feed_quality_state"] in {"STALE", "DOWN"}
        assert status["paper_execution_enabled"] is False
        assert status["broker_execution_ready"] is False
        assert status["live_trading_enabled"] is False
        assert status["last_market_bar_close_ts"] == "2026-01-01T00:00:00Z"
        assert status["ws_state"] == "STALE"
        assert status["binance"]["instance_id"] == "binance-a"
        assert status["binance"]["restart_count"] == 0

        # Repeat status call while still stale; event should be emitted once.
        _ = state.status_payload()
        stale_events = [
            json.loads(line)
            for line in state.runtime_event_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len([evt for evt in stale_events if evt.get("type") == "DATA_STALE"]) == 1

        ws_payload["ws_state"] = "HEALTHY"
        ws_payload["staleness_s"] = 1.0
        ws_payload["status_seq"] = 2
        ws_payload["gaps_detected_5m"] = 0
        ws_payload["last_kline_close_ts"] = "2026-01-01T00:01:00Z"
        status_recovered = state.status_payload()
        assert status_recovered["market_data_ready"] is True
        assert status_recovered["feed_quality_state"] in {"HEALTHY", "DEGRADED"}
        assert status_recovered["paper_execution_enabled"] is True
        assert status_recovered["execution_frozen"] is False
        assert status_recovered["frozen_reason"] is None

        events = [
            json.loads(line)
            for line in state.runtime_event_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len([evt for evt in events if evt.get("type") == "DATA_RECOVERED"]) == 1
    finally:
        server.shutdown()
        server.server_close()


def test_control_plane_detects_sidecar_restart_by_instance_id(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "drift_report.json").write_text(
        '{"go_live_state":"green","paper_only":false,"reasons":[],"metrics":{}}',
        encoding="utf-8",
    )
    ws_payload = {
        "instance_id": "binance-1",
        "started_at_ts": "2026-01-01T00:00:00Z",
        "status_seq": 1,
        "ws_state": "HEALTHY",
        "staleness_s": 1.0,
        "gaps_detected_5m": 0,
        "last_kline_close_ts": "2026-01-01T00:00:00Z",
    }

    class _BinanceStatusHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

        def do_GET(self) -> None:  # noqa: N802
            body = json.dumps(ws_payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), _BinanceStatusHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        state = ControlPlaneState(
            artifact_dir=artifact_dir,
            ops_state_path=tmp_path / "state.json",
            binance_status_url=f"http://127.0.0.1:{server.server_port}/status",
        )
        state.switch_mode("paper")
        first = state.status_payload()
        assert first["binance"]["restart_count"] == 0

        ws_payload["instance_id"] = "binance-2"
        ws_payload["started_at_ts"] = "2026-01-01T00:01:00Z"
        ws_payload["status_seq"] = 1
        ws_payload["last_kline_close_ts"] = "2026-01-01T00:01:00Z"
        second = state.status_payload()
        assert second["binance"]["restart_count"] == 1

        events = [
            json.loads(line)
            for line in state.runtime_event_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len([evt for evt in events if evt.get("type") == "SIDECAR_RESTARTED"]) == 1
    finally:
        server.shutdown()
        server.server_close()


def test_control_plane_noncore_stale_does_not_freeze_core(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    (artifact_dir / "drift_report.json").write_text(
        '{"go_live_state":"green","paper_only":false,"reasons":[],"metrics":{}}',
        encoding="utf-8",
    )
    ws_payload = {
        "instance_id": "binance-3",
        "started_at_ts": "2026-01-01T00:00:00Z",
        "status_seq": 2,
        "ws_state": "STALE",
        "feed_quality_state": "STALE",
        "staleness_s": 9999.0,
        "gaps_detected_5m": 4,
        "last_kline_close_ts": "2026-01-01T00:02:00Z",
        "symbol_status": {
            "BTCUSDT": {"ws_state": "HEALTHY", "staleness_s": 0.5, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:02:00Z"},
            "ETHUSDT": {"ws_state": "HEALTHY", "staleness_s": 0.7, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:02:00Z"},
            "SOLUSDT": {"ws_state": "STALE", "staleness_s": 9999.0, "gaps_detected_5m": 4, "last_kline_close_ts": "2026-01-01T00:00:00Z"},
        },
    }

    class _BinanceStatusHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A003
            return

        def do_GET(self) -> None:  # noqa: N802
            body = json.dumps(ws_payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), _BinanceStatusHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        state = ControlPlaneState(
            artifact_dir=artifact_dir,
            ops_state_path=tmp_path / "state.json",
            binance_status_url=f"http://127.0.0.1:{server.server_port}/status",
        )
        state.switch_mode("paper")
        payload = state.status_payload()
        assert payload["execution_frozen"] is False
        assert payload["feed_quality_state"] == "DEGRADED"
    finally:
        server.shutdown()
        server.server_close()
